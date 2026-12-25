package com.example.smartcard.ui.releases

import android.view.*
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.recyclerview.widget.*
import com.example.smartcard.R

data class ReleaseRow(val id: String, val title: String, val body: String, val selected: Boolean = false, val status: String? = null, val statusText: String? = null)
class ReleaseRowAdapter(private val click: (String) -> Unit) : ListAdapter<ReleaseRow, ReleaseRowAdapter.Holder>(object : DiffUtil.ItemCallback<ReleaseRow>() {
    override fun areItemsTheSame(old: ReleaseRow, new: ReleaseRow) = old.id == new.id
    override fun areContentsTheSame(old: ReleaseRow, new: ReleaseRow) = old == new
}) {
    class Holder(view: View) : RecyclerView.ViewHolder(view)
    override fun onCreateViewHolder(parent: ViewGroup, type: Int) = Holder(LayoutInflater.from(parent.context).inflate(R.layout.item_live_release, parent, false))
    override fun onBindViewHolder(holder: Holder, position: Int) {
        val row = getItem(position)
        holder.itemView.apply {
            tag = row.id; isSelected = row.selected
            findViewById<TextView>(R.id.release_row_status).apply {
                isVisible = row.statusText != null; text = row.statusText
                row.status?.let { com.example.smartcard.ui.common.StatusBadge.apply(this, it) }
            }
            findViewById<TextView>(R.id.release_row_title).text = row.title
            findViewById<TextView>(R.id.release_row_body).text = row.body
            findViewById<TextView>(R.id.release_row_body).isVisible = row.body.isNotBlank()
            findViewById<TextView>(R.id.release_row_selected).isVisible = row.selected
            setOnClickListener { click(row.id) }
        }
    }
}
