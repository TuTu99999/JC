package com.example.smartcard.ui.deployments

import android.view.*
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.recyclerview.widget.*
import com.example.smartcard.R

class DeploymentRowAdapter(private val open: (DeploymentEvent) -> Unit, private val investigate: ((DeploymentEvent) -> Unit)?) :
    ListAdapter<DeploymentEvent, DeploymentRowAdapter.Holder>(object : DiffUtil.ItemCallback<DeploymentEvent>() {
        override fun areItemsTheSame(old: DeploymentEvent, new: DeploymentEvent) = old.key == new.key
        override fun areContentsTheSame(old: DeploymentEvent, new: DeploymentEvent) = old == new
    }) {
    class Holder(view: View) : RecyclerView.ViewHolder(view)
    override fun onCreateViewHolder(parent: ViewGroup, type: Int) = Holder(LayoutInflater.from(parent.context).inflate(R.layout.item_deployment_row, parent, false))
    override fun onBindViewHolder(holder: Holder, position: Int) {
        val row = getItem(position); val view = holder.itemView; val c = view.context
        view.tag = row.key
        view.findViewById<TextView>(R.id.deploy_row_title).text = row.title
        view.findViewById<TextView>(R.id.deploy_row_meta).text = row.meta
        view.findViewById<TextView>(R.id.deploy_row_detail).apply { text = row.detail; isVisible = row.detail.isNotBlank() }
        view.findViewById<View>(R.id.deploy_row_current).isVisible = row.current
        view.findViewById<TextView>(R.id.deploy_row_status).apply {
            // Short labels, as in the web list; the detail screen keeps the full sentence.
            text = when (row.status) { "SUCCEEDED" -> c.getString(R.string.deploy_status_succeeded); "FAILED" -> c.getString(R.string.deploy_status_failed)
                else -> DeploymentText.status(c, row.status) }
            com.example.smartcard.ui.common.StatusBadge.apply(this, row.status)
        }
        view.findViewById<View>(R.id.deploy_row_investigate).apply {
            isVisible = investigate != null && row.kind == "deployment"
            setOnClickListener { investigate?.invoke(row) }
        }
        view.setOnClickListener { open(row) }
    }
}
