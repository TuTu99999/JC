package com.example.smartcard.ui.quota

import android.os.Bundle
import android.view.*
import android.widget.TextView
import androidx.core.view.*
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.example.smartcard.ui.releases.ReleaseRowAdapter
import com.google.android.material.bottomsheet.*
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.launch

class QuotaChoiceSheet : BottomSheetDialogFragment() {
    companion object {
        fun create(kind: String, state: QuotaState, route: String) = QuotaChoiceSheet().apply {
            arguments = Bundle().apply {
                putString("kind", kind); putString("route", route)
                putLong("generation", state.scope?.generation ?: 0); putString("account", state.scope?.accountId)
                putString("selected", when (kind) { "card" -> state.cardId; "grant" -> state.grantStatus; "type" -> state.ledgerType; else -> state.ledgerStatus } ?: "all")
            }
        }
    }
    private var selected = "all"
    private var query = ""
    override fun onCreate(state: Bundle?) {
        super.onCreate(state); selected = (state ?: requireArguments()).getString("selected", "all"); query = state?.getString("query").orEmpty()
    }
    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, state: Bundle?): View = inflater.inflate(R.layout.bottom_sheet_request_picker, container, false)
    override fun onViewCreated(view: View, state: Bundle?) {
        val parent = requireParentFragment(); val args = requireArguments()
        val container = (requireActivity().application as ReleasePassApplication).container
        val route = args.getString("route")!!
        val vm = ViewModelProvider(parent, container.quotaFactory(route, parent.arguments?.getString("card_id"), parent.arguments?.getString("grant_id")))[QuotaViewModel::class.java]
        val kind = args.getString("kind")!!
        view.findViewById<TextView>(R.id.picker_title).setText(when (kind) { "card" -> R.string.quota_live_choose_card; "type" -> R.string.quota_live_type; else -> R.string.quota_live_status })
        lateinit var adapter: ReleaseRowAdapter
        fun render() {
            val options = QuotaText.choices(requireContext(), vm.state.value, kind, route)
            val filtered = options.filter { query.isBlank() || it.title.contains(query, true) || it.body.contains(query, true) }
            adapter.submitList(filtered.map { it.copy(selected = it.id == selected) })
            view.findViewById<View>(R.id.picker_empty).isVisible = filtered.isEmpty()
            view.findViewById<View>(R.id.picker_apply).isEnabled = options.any { it.id == selected }
            view.findViewById<TextView>(R.id.picker_summary).setText(if (options.any { it.id == selected }) R.string.picker_single_selected else R.string.picker_not_selected)
        }
        adapter = ReleaseRowAdapter { selected = it; render() }
        view.findViewById<RecyclerView>(R.id.picker_list).adapter = adapter
        view.findViewById<TextInputEditText>(R.id.picker_search).apply { setText(query); doAfterTextChanged { query = it.toString(); render() } }
        view.findViewById<View>(R.id.picker_cancel).setOnClickListener { dismiss() }
        view.findViewById<View>(R.id.picker_apply).setOnClickListener {
            if (kind == "card") vm.chooseCard(selected.takeUnless { it == "all" }) else vm.filter(kind, selected.takeUnless { it == "all" })
            dismiss()
        }
        val padding = view.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(view) { root, insets ->
            val typing = insets.isVisible(WindowInsetsCompat.Type.ime())
            root.findViewById<View>(R.id.picker_summary).isVisible = !typing
            root.setPadding(root.paddingLeft, root.paddingTop, root.paddingRight, if (typing) (8 * resources.displayMetrics.density).toInt() else padding + insets.getInsets(WindowInsetsCompat.Type.systemBars()).bottom)
            insets
        }
        viewLifecycleOwner.lifecycleScope.launch { viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { ui ->
            if (ui.scope?.generation != args.getLong("generation") || ui.scope?.accountId != args.getString("account")) dismiss()
            else render()
        } } }
    }
    override fun onStart() {
        super.onStart(); dialog?.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        val sheet = (dialog as BottomSheetDialog).findViewById<View>(com.google.android.material.R.id.design_bottom_sheet) ?: return
        sheet.layoutParams = sheet.layoutParams.apply { height = ViewGroup.LayoutParams.MATCH_PARENT }
        BottomSheetBehavior.from(sheet).apply { maxHeight = (resources.displayMetrics.heightPixels * .88).toInt(); skipCollapsed = true; state = BottomSheetBehavior.STATE_EXPANDED }
    }
    override fun onSaveInstanceState(out: Bundle) { out.putString("selected", selected); out.putString("query", query); super.onSaveInstanceState(out) }
    override fun onDestroyView() { view?.findViewById<RecyclerView>(R.id.picker_list)?.adapter = null; super.onDestroyView() }
}
