package com.example.smartcard.ui.account

import android.content.ClipData
import android.content.ClipboardManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Bundle
import android.view.View
import android.widget.*
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.ActionSheet
import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.ui.common.AppGuides
import com.example.smartcard.ui.common.GuideTopic
import com.example.smartcard.ui.releases.ReleaseRowAdapter
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.example.smartcard.ui.common.showForView
import com.google.android.material.textfield.*
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.combine

class LiveAccountController(private val fragment:Fragment,private val route:String) {
    companion object {
        val routes=setOf("profile","photo","change_pin","recovery")
        val accountRoutes=setOf("profile","photo","recovery")
    }
    private val host get()=fragment.requireActivity() as MainActivity
    private val container get()=(host.application as ReleasePassApplication).container
    private var model:AccountFeatureViewModel?=null
    private var bitmap:Bitmap?=null
    private var displayedPhoto:ByteArray?=null
    private val picker=if(route=="photo")fragment.registerForActivityResult(ActivityResultContracts.OpenDocument()){uri->if(uri!=null)model?.selectPhoto(uri)}else null
    private fun open(route:String,key:String?=null,id:String?=null)=host.navigate(route,if(key==null)null else Bundle().apply{putString(key,id)})
    fun bind(view:View) {
        val title=when(route){"profile"->R.string.account_profile_title;"photo"->R.string.account_photo_title;"receipts","archives","receipt_detail"->R.string.account_receipts_title;else->null}
        title?.let { host.findViewById<TextView>(R.id.page_title).setText(it) }
        if(route=="recovery"){RecoveryBinding.bind(fragment,view);return}
        val vm=ViewModelProvider(fragment,container.accountFactory(route,fragment.arguments?.getString("card_id"),fragment.arguments?.getString("receipt_id")))[AccountFeatureViewModel::class.java];model=vm
        view.findViewById<View>(R.id.account_help).apply {
            isVisible = route == "change_pin"
            setOnClickListener { AppGuides.show(fragment, GuideTopic.forError(vm.state.value.error?.code, GuideTopic.PIN)) }
        }
        view.findViewById<View>(R.id.account_refresh).setOnClickListener { vm.refresh() }
        view.findViewById<View>(R.id.account_retry).setOnClickListener { vm.retry() }
        view.findViewById<View>(R.id.account_recovery).setOnClickListener { open("recovery") }
        val adapter=view.findViewById<RecyclerView>(R.id.account_list)?.let { list->ReleaseRowAdapter { id->onRow(id,vm) }.also { list.adapter=it } }
        view.findViewById<TextInputEditText>(R.id.account_search)?.apply { setText(vm.state.value.query);doAfterTextChanged { vm.query(it.toString()) } }
        val profileInputs=if(route=="profile")bindProfile(view,vm)else emptyList()
        if(route=="photo") {
            view.findViewById<View>(R.id.account_photo_choose).setOnClickListener { picker?.launch(arrayOf("image/jpeg","image/png")) }
            view.findViewById<View>(R.id.account_photo_upload).setOnClickListener {
                MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.account_save_photo).setMessage(R.string.account_photo_confirm)
                    .setNegativeButton(R.string.picker_cancel,null).setPositiveButton(R.string.picker_apply){_,_->vm.uploadPhoto()}.showForView(fragment)
            }
        }
        if(route=="change_pin") {
            view.findViewById<View>(R.id.account_pin_connect).setOnClickListener { open("card") }
            view.findViewById<View>(R.id.pin_change).setOnClickListener {
                MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.pin_change).setMessage(R.string.account_pin_confirm)
                    .setNegativeButton(R.string.picker_cancel,null).setPositiveButton(R.string.picker_apply){_,_->
                        val old=view.findViewById<TextInputEditText>(R.id.pin_old);val new=view.findViewById<TextInputEditText>(R.id.pin_new);val confirm=view.findViewById<TextInputEditText>(R.id.pin_confirm)
                        val a=old.text.toString();val b=new.text.toString();val c=confirm.text.toString()
                        old.text?.clear();new.text?.clear();confirm.text?.clear();vm.changePin(a,b,c)
                    }.showForView(fragment)
            }
        }
        var resumed=false
        fragment.viewLifecycleOwner.lifecycle.addObserver(object:DefaultLifecycleObserver {
            override fun onResume(owner:LifecycleOwner){if(resumed&&route !in setOf("profile","photo","change_pin"))vm.refresh();resumed=true}
            override fun onStop(owner:LifecycleOwner){for(id in listOf(R.id.pin_old,R.id.pin_new,R.id.pin_confirm))view.findViewById<TextInputEditText>(id)?.text?.clear()}
            override fun onDestroy(owner:LifecycleOwner){view.findViewById<RecyclerView>(R.id.account_list)?.adapter=null;view.findViewById<ImageView>(R.id.account_photo_image)?.setImageDrawable(null);bitmap?.recycle();bitmap=null;displayedPhoto=null}
        })
        fragment.viewLifecycleOwner.lifecycleScope.launch { fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED){combine(vm.state,container.recoveryJournal.state,container.bridge.state){s,records,card->Triple(s,records.any { it.owner==container.recoveryNetwork.owner() },card)}.collect { (s,pendingRecovery,bridge)->
            view.findViewById<View>(R.id.account_loading).isVisible=s.loading||s.busy
            view.findViewById<TextView>(R.id.account_error).apply { isVisible=s.error!=null;text=s.error?.let{if(s.conflict)fragment.getString(R.string.deploy_live_conflict)else LiveUiText.error(context,it)}.orEmpty() }
            view.findViewById<View>(R.id.account_refresh).isEnabled=!s.loading&&!s.busy
            view.findViewById<View>(R.id.account_retry).apply { isVisible=s.uncertain&&route in setOf("profile","photo");isEnabled=!s.busy }
            view.findViewById<View>(R.id.account_recovery).apply { isVisible=pendingRecovery||s.uncertain||s.error?.code in setOf("RECOVERY_REQUIRED","RECOVERY_STORAGE_UNAVAILABLE","PIN_CHANGE_PENDING");isEnabled=!s.busy }
            view.findViewById<TextView>(R.id.account_message).apply { isVisible=s.message!=null;setText(if(s.message=="pin_changed")R.string.account_pin_changed else R.string.account_saved) }
            when(route) {
                "profile"->renderProfile(view,s,profileInputs)
                "photo"->renderPhoto(view,s)
                "change_pin"->{view.findViewById<View>(R.id.pin_change).isEnabled=s.editable&&container.bridge.state.value.connected&&s.cards.any { it.status=="ACTIVE" };for(id in listOf(R.id.pin_old,R.id.pin_new,R.id.pin_confirm))view.findViewById<View>(id).isEnabled=s.editable}
                else->{
                    val rows=AccountRows.rows(view.context,s,route,fragment.arguments?.getString("card_id"))
                    val finalRows=rows
                    adapter?.submitList(finalRows)
                    view.findViewById<View>(R.id.account_empty).isVisible=!s.loading&&s.error==null&&finalRows.isEmpty()
                    view.findViewById<TextView>(R.id.account_summary).text=if(route in setOf("receipts","receipt_detail","archives"))fragment.getString(R.string.account_receipts_backend)else s.account?.username.orEmpty()
                    view.findViewById<View>(R.id.account_more).apply { isVisible=s.nextOffset!=null;isEnabled=!s.busy&&!s.loading;setOnClickListener { vm.more() } }
                }
            }
        } } }
    }
    private fun onRow(id:String,vm:AccountFeatureViewModel) {
        val s=vm.state.value
        when {
            id.startsWith("receipt:")->s.receipts.find { it.id==id.substringAfter(':') }?.let { receipt->
                val body=AccountRows.receiptBody(fragment.requireContext(),receipt)
                MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(receipt.id).setMessage(body).setNegativeButton(R.string.picker_cancel,null)
                    .setPositiveButton(R.string.quota_live_copy){_,_->fragment.requireContext().getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(receipt.id,body))}.showForView(fragment)
            }
            id=="logout"->fragment.viewLifecycleOwner.lifecycleScope.launch { container.auth.logout() }
            else->AccountRows.rows(fragment.requireContext(),s,route,fragment.arguments?.getString("card_id")).find { it.id==id }?.let { MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(it.title).setMessage(it.body).setPositiveButton(R.string.action_understood,null).showForView(fragment) }
        }
    }
    private fun bindProfile(view:View,vm:AccountFeatureViewModel):List<TextInputEditText> {
        val group=view.findViewById<LinearLayout>(R.id.account_profile_fields)
        val inputs=listOf(R.string.account_name,R.string.account_email,R.string.account_department,R.string.account_job_title).map { title->
            val field=fragment.layoutInflater.inflate(R.layout.item_account_field,group,false) as TextInputLayout;field.setHint(title);group.addView(field);(field.editText as TextInputEditText).apply { id=View.generateViewId();filters=arrayOf(android.text.InputFilter.LengthFilter(if(title==R.string.account_email)254 else 128)) }
        }
        inputs.forEach { field->field.doAfterTextChanged { if(inputs[1].isEnabled)vm.draft(inputs[0].text.toString(),inputs[1].text.toString(),inputs[2].text.toString(),inputs[3].text.toString()) } }
        view.findViewById<View>(R.id.account_profile_save).setOnClickListener {
            MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.account_save_profile).setMessage(R.string.account_profile_confirm)
                .setNegativeButton(R.string.picker_cancel,null).setPositiveButton(R.string.picker_apply){_,_->vm.save()}.showForView(fragment)
        }
        view.findViewById<View>(R.id.account_profile_photo).setOnClickListener { open("photo") }
        return inputs
    }
    private fun renderProfile(view:View,s:AccountFeatureState,inputs:List<TextInputEditText>) {
        view.findViewById<TextView>(R.id.account_profile_metadata).text=s.profile?.let { fragment.getString(R.string.account_profile_metadata,it.employeeCode,it.cardId ?: "—",it.version,AccountRows.time(it.syncedAt)) }.orEmpty()
        inputs.forEach { it.isEnabled=false }
        val draft=s.draft
        if(draft!=null)inputs.zip(listOf(draft.name,draft.email,draft.department,draft.title)).forEach { (field,value)->if(field.text.toString()!=value)field.setText(value) }
        inputs.forEachIndexed { index, input -> input.isEnabled=index==1&&s.editable&&draft!=null }
        view.findViewById<View>(R.id.account_profile_save).isEnabled=s.editable&&draft!=null
    }
    private fun renderPhoto(view:View,s:AccountFeatureState) {
        val bytes=s.selectedPhoto ?: s.photo
        if(bytes!==displayedPhoto){val old=bitmap;bitmap=bytes?.let{BitmapFactory.decodeByteArray(it,0,it.size)};view.findViewById<ImageView>(R.id.account_photo_image).setImageBitmap(bitmap);old?.recycle();displayedPhoto=bytes}
        view.findViewById<TextView>(R.id.account_photo_metadata).text=fragment.getString(R.string.account_photo_metadata,s.profile?.photoHash ?: "—")
        view.findViewById<View>(R.id.account_photo_choose).isVisible=false
        view.findViewById<View>(R.id.account_photo_upload).isVisible=false
    }
}
