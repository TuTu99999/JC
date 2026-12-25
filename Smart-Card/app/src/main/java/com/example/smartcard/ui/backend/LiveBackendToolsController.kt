package com.example.smartcard.ui.backend

import android.app.Activity
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Bundle
import android.view.View
import android.view.WindowManager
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
import com.example.smartcard.core.permissions.RoleUiPolicy
import com.example.smartcard.ui.common.showForView
import com.example.smartcard.ui.releases.*
import com.google.android.material.button.MaterialButton
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.*
import kotlinx.coroutines.launch

class LiveBackendToolsController(private val fragment:Fragment,private val route:String) {
    private val host get()=fragment.requireActivity() as MainActivity
    private val container get()=(host.application as ReleasePassApplication).container
    private var model:BackendToolsViewModel?=null
    private var pendingProof:BackendAction?=null
    private var bitmap:Bitmap?=null
    private var displayed:ByteArray?=null
    private val proofPicker=fragment.registerForActivityResult(ActivityResultContracts.OpenDocument()){uri->val action=pendingProof ?: model?.state?.value?.tool?.let { tool->BackendAction.entries.singleOrNull { it.tool==tool&&it.proof } };pendingProof=null;if(uri!=null&&action!=null)model?.importProof(action,uri)}
    private val apkPicker=fragment.registerForActivityResult(ActivityResultContracts.OpenDocument()){uri->if(uri!=null)model?.verification(uri)}
    private val exporter=fragment.registerForActivityResult(ActivityResultContracts.StartActivityForResult()){result->model?.export(if(result.resultCode==Activity.RESULT_OK)result.data?.data else null)}
    fun bind(view:View) {
        val feature=fragment.arguments?.getString("tool")?.let { runCatching { BackendTool.valueOf(it) }.getOrNull() }
        val vm=ViewModelProvider(fragment,container.backendToolsFactory(feature,fragment.arguments?.getString("reference")))[BackendToolsViewModel::class.java];model=vm
        host.findViewById<TextView>(R.id.page_title).setText(feature?.let(BackendToolsText::title) ?: R.string.backend_tools_title)
        val adapter=ReleaseRowAdapter { id->if(feature==null)open(host,BackendTool.valueOf(id))else vm.select(id) }
        view.findViewById<RecyclerView>(R.id.account_list).adapter=adapter
        view.findViewById<View>(R.id.account_refresh).setOnClickListener { vm.refresh() }
        view.findViewById<View>(R.id.account_retry).setOnClickListener { vm.retry() }
        view.findViewById<View>(R.id.account_more).setOnClickListener { vm.more() }
        view.findViewById<View>(R.id.account_recovery).setOnClickListener { host.navigate("recovery") }
        view.findViewById<TextInputEditText>(R.id.account_search).doAfterTextChanged { vm.query(it.toString()) }
        val reference=view.findViewById<TextInputEditText>(R.id.backend_reference)
        reference.setText(vm.state.value.reference);reference.doAfterTextChanged { vm.reference(it.toString()) }
        fragment.viewLifecycleOwner.lifecycle.addObserver(object:DefaultLifecycleObserver {
            override fun onStop(owner:LifecycleOwner){if(!host.isChangingConfigurations)vm.background()}
            override fun onDestroy(owner:LifecycleOwner){view.findViewById<RecyclerView>(R.id.account_list).adapter=null;view.findViewById<ImageView>(R.id.backend_photo).setImageDrawable(null);bitmap?.recycle();bitmap=null;displayed=null;host.window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)}
        })
        fragment.viewLifecycleOwner.lifecycleScope.launch { fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED){vm.state.collect { s->
            view.findViewById<View>(R.id.account_loading).isVisible=s.loading||s.busy
            view.findViewById<TextView>(R.id.account_error).apply { isVisible=s.error!=null;text=s.error?.let { LiveUiText.error(context,it) }.orEmpty() }
            view.findViewById<View>(R.id.account_refresh).isEnabled=!s.loading&&!s.busy
            view.findViewById<View>(R.id.account_retry).apply { isVisible=s.uncertain&&s.retryAvailable;isEnabled=!s.busy }
            view.findViewById<View>(R.id.account_recovery).isVisible=s.uncertain||s.error?.code in setOf("RECOVERY_REQUIRED","RECOVERY_STORAGE_UNAVAILABLE")
            view.findViewById<TextView>(R.id.account_message).apply { isVisible=s.saved;setText(R.string.backend_done) }
            view.findViewById<TextView>(R.id.account_summary).text=fragment.getString(when {
                s.secretReady->R.string.backend_secret
                feature==BackendTool.QUOTA_CLAIM->R.string.backend_claim_note
                feature==BackendTool.VERIFICATION_TEST->R.string.backend_lab_note
                feature==BackendTool.QUOTA_RESTORE->R.string.backend_restore_note
                feature in setOf(BackendTool.DECISION_COMPLETE,BackendTool.QUOTA_RECONCILE)->R.string.backend_manual_note
                feature!=null&&BackendAction.entries.any { it.tool==feature&&it.proof }->R.string.backend_proof_note
                else->R.string.backend_tools_title
            })
            val rows=if(feature==null)s.account?.let { actor->BackendTool.entries.filter { RoleUiPolicy.toolVisible(it,actor,s.projectId) }.map { ReleaseRow(it.name,fragment.getString(BackendToolsText.title(it)),"") } }.orEmpty()
                else s.directory.items.map { record->ReleaseRow(record.id,record.title,record.fields.entries.joinToString("\n"){"${it.key}: ${it.value}"}+(record.status?.let { "\n$it" } ?: ""),s.selected==record.id) }
            adapter.submitList(rows.filter { s.query.isBlank()||(it.title+it.body).contains(s.query,true) })
            view.findViewById<View>(R.id.account_empty).isVisible=!s.loading&&rows.isEmpty()&&s.error==null&&feature !in setOf(BackendTool.DECISION_COMPLETE,BackendTool.QUOTA_RECONCILE)
            val needsReference=feature in setOf(BackendTool.ENROLLMENT,BackendTool.DECISION_COMPLETE,BackendTool.QUOTA_RECONCILE)
            view.findViewById<View>(R.id.backend_reference_layout).isVisible=needsReference
            reference.isEnabled=s.editable
            if(needsReference&&!reference.hasFocus()&&reference.text.toString()!=s.reference)reference.setText(s.reference)
            view.findViewById<View>(R.id.account_more).apply { isVisible=s.nextCursor!=null;isEnabled=s.editable }
            val actions=view.findViewById<LinearLayout>(R.id.backend_actions);actions.removeAllViews()
            fun button(label:Int,enabled:Boolean=s.editable,click:()->Unit){actions.addView(MaterialButton(view.context,null,com.google.android.material.R.attr.materialButtonOutlinedStyle).apply { setText(label);isEnabled=enabled;setOnClickListener { click() } })}
            if(s.proofReady)actions.addView(TextView(view.context).apply { setText(R.string.backend_proof_ready) })
            if(feature!=null){
                if(feature==BackendTool.CARD_PHOTO)button(R.string.account_photo_title,s.editable&&s.record!=null){vm.photo()}
                else if(feature !in setOf(BackendTool.CSV,BackendTool.QUOTA_RECONCILE,BackendTool.ENROLLMENT))button(R.string.backend_inspect,s.editable&&(s.record!=null||s.reference.isNotBlank())){vm.inspect()}
                if(feature in setOf(BackendTool.ARTIFACTS,BackendTool.CSV))button(R.string.backend_download,s.editable&&(feature==BackendTool.CSV||s.record!=null)){vm.download()}
                if(feature==BackendTool.VERIFICATION_TEST)button(R.string.backend_choose_apk,s.editable&&s.record!=null){
                    MaterialAlertDialogBuilder(view.context).setTitle(R.string.backend_choose_apk).setMessage(R.string.backend_lab_note).setNegativeButton(R.string.picker_cancel,null).setPositiveButton(R.string.picker_apply){_,_->if(vm.chooseVerification())apkPicker.launch(arrayOf("application/vnd.android.package-archive","application/octet-stream"))}.showForView(fragment)
                }
                BackendAction.entries.filter { it.tool==feature }.forEach { action->
                    val permitted=s.account?.let { BackendRules.permitted(feature,it,s.projectId,BuildConfig.DEBUG) }==true
                    val ownerAllowed=action !in setOf(BackendAction.ARCHIVE_RECEIPTS,BackendAction.PIN_EVENT,BackendAction.CLAIM_TICKET,BackendAction.COMPLETE_GRANT)||s.record?.ownerId==s.account?.id
                    if(permitted&&ownerAllowed){
                        if(action.proof)button(R.string.backend_proof,s.editable){if(vm.chooseProof(action)){pendingProof=action;proofPicker.launch(arrayOf("application/json","text/plain"))}}
                        if(!action.proof||s.proofAction==action) {
                            val usable=when(action){
                                BackendAction.CREATE_RUNNER->true
                                BackendAction.FINISH_ENROLLMENT,BackendAction.COMPLETE_DECISION,BackendAction.RECONCILE_SPEND->s.reference.isNotBlank()
                                BackendAction.DISABLE_RUNNER,BackendAction.ROTATE_RUNNER->s.record?.fields?.get("active")=="true"
                                BackendAction.CLAIM_TICKET->s.record?.status in setOf("PENDING_ACCEPTANCE","CLAIMING","PENDING_RECONCILIATION")
                                BackendAction.COMPLETE_GRANT->s.record?.status in setOf("CLAIMING","PENDING_RECONCILIATION")
                                BackendAction.CONFIRM_RESTORE->s.record?.fields?.get("reconciliation_required")=="true"
                                BackendAction.REVOCATION_SYNC->s.record?.status=="REVOKED"
                                BackendAction.EMERGENCY_REVOKE->s.record?.status in setOf("ISSUED","INVALIDATED")
                                BackendAction.MARK_UNKNOWN->s.record?.status in setOf("STARTED","UNKNOWN")
                                else->s.record!=null
                            }
                            button(BackendToolsText.action(action),s.editable&&usable){edit(vm,s,action)}
                        }
                    }
                }
            }
            if(s.document!=null)button(R.string.backend_result,!s.busy){MaterialAlertDialogBuilder(view.context).setTitle(R.string.backend_result).setMessage(s.document).setPositiveButton(R.string.action_understood,null).showForView(fragment)}
            if(s.exportReady)button(R.string.backend_export,!s.busy){
                if(!vm.choosingExport())return@button
                val mime=when {s.exportName.endsWith(".apk")->"application/vnd.android.package-archive";s.exportName.endsWith(".csv")->"text/csv";else->"application/json"}
                try{exporter.launch(Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(mime).putExtra(Intent.EXTRA_TITLE,s.exportName))}catch(_:Exception){vm.export(null)}
            }
            if(s.secretReady)host.window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)else host.window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
            if(displayed!==s.photo){val old=bitmap;bitmap=s.photo?.let { BitmapFactory.decodeByteArray(it,0,it.size) };view.findViewById<ImageView>(R.id.backend_photo).apply {setImageBitmap(bitmap);isVisible=bitmap!=null};old?.recycle();displayed=s.photo}
        } } }
    }
    private fun edit(vm:BackendToolsViewModel,s:BackendToolsState,action:BackendAction) {
        val fields=when(action){
            BackendAction.CREATE_RUNNER->listOf("name" to R.string.backend_name)
            BackendAction.START_ENROLLMENT->listOf("key_validity_days" to R.string.backend_key_validity_days,"pin_validity_days" to R.string.backend_pin_validity_days)
            BackendAction.FINISH_ENROLLMENT->listOf("enrollment_id" to R.string.backend_enrollment_id)
            BackendAction.COMPLETE_DECISION,BackendAction.RECONCILE_SPEND->listOf("challenge_id" to R.string.backend_challenge_id)
            BackendAction.CONFIRM_RESTORE,BackendAction.EMERGENCY_REVOKE,BackendAction.MARK_UNKNOWN->listOf("reason" to R.string.backend_reason)
            else->emptyList()
        }
        val content=fragment.layoutInflater.inflate(R.layout.dialog_account_editor,null)
        val group=content.findViewById<LinearLayout>(R.id.account_editor_fields)
        val inputs=fields.associate { (key,label)->
            val field=fragment.layoutInflater.inflate(R.layout.item_account_field,group,false) as TextInputLayout
            field.setHint(label);group.addView(field)
            key to (field.editText as TextInputEditText).apply {id=View.generateViewId();isSaveEnabled=false;filters=arrayOf(android.text.InputFilter.LengthFilter(if(key=="reason")4096 else 128));if(key.endsWith("days"))inputType=android.text.InputType.TYPE_CLASS_NUMBER;setText(when(key){"enrollment_id","challenge_id"->s.reference;else->""})}
        }
        val ack=if(action==BackendAction.CONFIRM_RESTORE)MaterialCheckBox(group.context).apply {setText(R.string.backend_restore_ack);group.addView(this)}else null
        TextView(group.context).apply {text=fragment.getString(R.string.backend_confirm_body,fragment.getString(BackendToolsText.action(action)),s.record?.title ?: s.reference);group.addView(this)}
        val dialog=MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(BackendToolsText.action(action)).setView(content).setNegativeButton(R.string.picker_cancel,null).setPositiveButton(R.string.picker_apply,null).showForView(fragment)
        dialog.getButton(androidx.appcompat.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val values=inputs.mapValues { it.value.text.toString().trim() }
            val request=BackendRequest(action,s.selected,values,if (action.proof && s.proofReady) "validated" else null,ack?.isChecked==true)
            if(s.account!=null&&BackendRules.command(request,s.account,s.projectId,s.record)){dialog.dismiss();vm.submit(s,action,values,ack?.isChecked==true)}else {inputs.values.forEach {if(it.text.isNullOrBlank()||it.inputType==android.text.InputType.TYPE_CLASS_NUMBER)it.error=fragment.getString(R.string.live_check_fields)};if(ack!=null&&!ack.isChecked)ack.error=fragment.getString(R.string.backend_restore_ack)}
        }
    }
    companion object {
        fun open(host:MainActivity,tool:BackendTool?=null,reference:String?=null)=host.navigate("backend_tools",Bundle().apply {putString("tool",tool?.name);putString("reference",reference)})
    }
}
