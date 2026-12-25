package com.example.smartcard.ui.home

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.example.smartcard.ui.common.*
import com.example.smartcard.ui.workspace.WorkspaceViewModel
import kotlinx.coroutines.launch

class ProjectsFragment : Fragment() {
    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, state: Bundle?): View =
        inflater.inflate(AppScreens.screens.getValue("projects").layout, container, false)
    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val host = requireActivity() as MainActivity
        val model = host.workspaceModel
        val adapter = ProjectAdapter { id -> if (model.select(id)) view.post { host.navigate("project_overview") } }
        val list = view.findViewById<RecyclerView>(R.id.live_projects_list)
        list.adapter = adapter
        view.findViewById<View>(R.id.projects_tools).setOnClickListener { com.example.smartcard.ui.backend.LiveBackendToolsController.open(host) }
        view.findViewById<View>(R.id.projects_profile).setOnClickListener { host.navigate("profile") }
        view.findViewById<View>(R.id.projects_recovery).setOnClickListener { host.navigate("recovery") }
        view.findViewById<View>(R.id.projects_retry).setOnClickListener { model.retryProjects() }
        view.findViewById<View>(R.id.projects_logout).setOnClickListener { model.logout() }
        viewLifecycleOwner.lifecycleScope.launch {
            viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { model.state.collect { state ->
                adapter.submitList(state.session?.let { account -> state.projects.map { ProjectAdapter.Row(it, account.account, it.id == state.selected?.id) } }.orEmpty())
                val showState = state.loading || state.error != null || state.projects.isEmpty()
                view.findViewById<View>(R.id.projects_state).isVisible = showState
                for (id in listOf(R.id.projects_tools, R.id.projects_profile, R.id.projects_quota, R.id.projects_recovery)) view.findViewById<View>(id).isVisible = false

                list.isVisible = !showState
                view.findViewById<View>(R.id.projects_loading).isVisible = state.loading
                view.findViewById<View>(R.id.projects_retry).isVisible = !state.loading
                view.findViewById<TextView>(R.id.projects_state_title).setText(when {
                    state.loading -> R.string.live_projects_loading
                    state.error != null -> R.string.live_projects_error
                    else -> R.string.live_projects_empty
                })
                view.findViewById<TextView>(R.id.projects_state_body).text = when {
                    state.loading -> getString(R.string.live_loading)
                    state.error != null -> LiveUiText.error(requireContext(), state.error)
                    else -> getString(R.string.live_projects_empty_body)
                }
            } }
        }
    }
    override fun onDestroyView() {
        view?.findViewById<RecyclerView>(R.id.live_projects_list)?.adapter = null
        super.onDestroyView()
    }
}
