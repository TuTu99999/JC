package com.example.smartcard.ui.deployments

import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.ui.releases.ReleaseRowAdapter

import android.os.Bundle
import android.view.*
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.google.android.material.bottomsheet.*
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.launch

/** Choices come exclusively from the parent form's scoped backend catalog. */
class DeploymentPicker : BottomSheetDialogFragment() {
    companion object {
        fun create(kind: String, state: DeploymentState, route: String) = DeploymentPicker().apply {
            arguments = Bundle().apply {
                putString("kind", kind); putString("route", route); putString("project", state.scope?.projectId)
                putLong("generation", state.scope?.sessionGeneration ?: 0)
                putStringArrayList("selected", ArrayList(when (kind) {
                    "target" -> listOfNotNull(state.targetId)
                    "device" -> listOf(state.device ?: "all")
                    "status" -> listOf(state.status ?: "all")
                    "kind" -> listOf(state.kind ?: "all")
                    else -> state.approvers
                }))
            }
        }
    }
    private val selected = linkedSetOf<String>()
    private var query = ""
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        selected.addAll((state ?: requireArguments()).getStringArrayList("selected").orEmpty())
        query = state?.getString("query").orEmpty()
    }
    override fun onCreateView(inflater: LayoutInflater, parent: ViewGroup?, state: Bundle?) = inflater.inflate(R.layout.bottom_sheet_request_picker, parent, false)
    override fun onStart() {
        super.onStart()
        dialog?.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        val sheet = (dialog as BottomSheetDialog).findViewById<View>(com.google.android.material.R.id.design_bottom_sheet) ?: return
        sheet.layoutParams = sheet.layoutParams.apply { height = ViewGroup.LayoutParams.MATCH_PARENT }
        BottomSheetBehavior.from(sheet).apply {
            maxHeight = (resources.displayMetrics.heightPixels * .88).toInt()
            skipCollapsed = true
            state = BottomSheetBehavior.STATE_EXPANDED
        }
    }
    override fun onViewCreated(view: View, state: Bundle?) {
        val parent = requireParentFragment()
        val container = (requireActivity().application as ReleasePassApplication).container
        val route = requireArguments().getString("route")!!
        val vm = ViewModelProvider(parent, container.deploymentFactory(route, parent.arguments?.getString("request_id"), parent.arguments?.getString("deployment_id"), parent.arguments?.getString("device_id")))[DeploymentViewModel::class.java]
        val kind = requireArguments().getString("kind")!!
        view.findViewById<TextView>(R.id.picker_title).setText(when (kind) {
            "target" -> R.string.rollback_target_label
            "approvers" -> R.string.picker_title_approvers
            "device" -> R.string.prepare_device_label
            "status" -> R.string.quota_live_status
            else -> R.string.deploy_live_all_events
        })
        var rows = emptyList<ReleaseRow>()
        fun limit() = if (kind == "approvers") vm.state.value.required else 1
        lateinit var adapter: ReleaseRowAdapter
        fun render() {
            val filtered = rows.filter { query.isBlank() || it.title.contains(query, true) || it.body.contains(query, true) }
            adapter.submitList(filtered.map { it.copy(selected = it.id in selected) })
            view.findViewById<View>(R.id.picker_empty).isVisible = filtered.isEmpty()
            view.findViewById<TextView>(R.id.picker_summary).text = if (kind == "approvers") getString(R.string.form_approvers_count, selected.size, limit()) else getString(if (selected.isEmpty()) R.string.picker_not_selected else R.string.picker_single_selected)
            view.findViewById<View>(R.id.picker_apply).isEnabled = selected.size == limit() && limit() > 0 && selected.all { id -> rows.any { it.id == id } }
        }
        adapter = ReleaseRowAdapter { id ->
            if (id in selected) selected.remove(id)
            else if (limit() == 1) { selected.clear(); selected.add(id) }
            else if (selected.size < limit()) selected.add(id)
            render()
        }
        view.findViewById<RecyclerView>(R.id.picker_list).adapter = adapter
        view.findViewById<TextInputEditText>(R.id.picker_search).apply {
            setText(query)
            doAfterTextChanged { query = it.toString(); render() }
        }
        val padding = view.paddingTop
        val compact = (8 * resources.displayMetrics.density).toInt()
        ViewCompat.setOnApplyWindowInsetsListener(view) { root, insets ->
            val typing = insets.isVisible(WindowInsetsCompat.Type.ime())
            root.findViewById<TextView>(R.id.picker_policy).apply {
                isVisible = kind == "approvers" && !typing
                text = getString(R.string.picker_required_count, limit())
            }
            root.findViewById<View>(R.id.picker_summary).isVisible = !typing
            root.setPadding(root.paddingLeft, if (typing) compact else padding, root.paddingRight,
                if (typing) compact else padding + insets.getInsets(WindowInsetsCompat.Type.systemBars()).bottom)
            insets
        }
        view.findViewById<View>(R.id.picker_cancel).setOnClickListener { dismiss() }
        view.findViewById<View>(R.id.picker_apply).setOnClickListener { if (kind in setOf("target", "approvers")) vm.choose(kind, selected.toList())
            else vm.filter(kind, selected.singleOrNull()?.takeUnless { it == "all" })
            dismiss() }
        viewLifecycleOwner.lifecycleScope.launch {
            viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { value ->
                if (value.scope?.projectId != requireArguments().getString("project") || value.scope?.sessionGeneration != requireArguments().getLong("generation")) dismiss()
                else {
                    rows = DeploymentText.choices(requireContext(), value, route, kind)
                    if (value.snapshot != null) selected.retainAll(rows.map { it.id }.toSet())
                    render()
                }
            } }
        }
    }
    override fun onSaveInstanceState(out: Bundle) {
        out.putStringArrayList("selected", ArrayList(selected)); out.putString("query", query)
        super.onSaveInstanceState(out)
    }
    override fun onDestroyView() { view?.findViewById<RecyclerView>(R.id.picker_list)?.adapter = null; super.onDestroyView() }
}
