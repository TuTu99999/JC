package com.example.smartcard.ui.home

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.recyclerview.widget.*
import com.example.smartcard.R
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.common.LiveUiText

class ProjectAdapter(private val selected: (String) -> Unit) : ListAdapter<ProjectAdapter.Row, ProjectAdapter.Holder>(object : DiffUtil.ItemCallback<Row>() {
    override fun areItemsTheSame(old: Row, new: Row) = old.project.id == new.project.id
    override fun areContentsTheSame(old: Row, new: Row) = old == new
}) {
    data class Row(val project: Project, val account: Account, val selected: Boolean)
    class Holder(view: View) : RecyclerView.ViewHolder(view)
    override fun onCreateViewHolder(parent: ViewGroup, type: Int) = Holder(LayoutInflater.from(parent.context).inflate(R.layout.item_live_project, parent, false))
    override fun onBindViewHolder(holder: Holder, position: Int) {
        val row = getItem(position)
        holder.itemView.apply {
            tag = row.project.id
            findViewById<TextView>(R.id.live_project_title).text = row.project.name
            findViewById<TextView>(R.id.live_project_roles).text = LiveUiText.roles(context, row.account, row.project.id)
            findViewById<View>(R.id.live_project_selected).isVisible = row.selected
            setOnClickListener { selected(row.project.id) }
        }
    }
}
