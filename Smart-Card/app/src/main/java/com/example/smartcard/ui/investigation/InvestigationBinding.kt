package com.example.smartcard.ui.investigation

import android.content.Context
import android.text.SpannableStringBuilder
import android.text.style.StyleSpan
import android.graphics.Typeface
import android.view.View
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.text.inSpans
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import com.example.smartcard.R
import com.example.smartcard.ReleasePassApplication
import com.example.smartcard.domain.model.InvestigationCase
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.deployments.DeploymentText
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch

/** Same wording and order as the web investigation page; PDF and raw evidence stay on the web. */
object InvestigationBinding {
    private val statuses = mapOf("QUEUED" to "Đang chờ", "COLLECTING" to "Đang thu thập", "ANALYZING" to "Đang phân tích", "REVIEWING" to "Đang tổng hợp",
        "COMPLETED" to "Đã tổng hợp", "PARTIAL" to "Thiếu một phần dữ liệu", "INSUFFICIENT_EVIDENCE" to "Chưa đủ bằng chứng",
        "FAILED" to "Chưa phân tích được", "CANCELLED" to "Đã hủy")
    private val issues = mapOf("AI_NOT_CONFIGURED" to "Chưa cấu hình kết nối AI qua 9Router.", "PROVIDER_UNAVAILABLE" to "Chưa kết nối được 9Router.",
        "PROVIDER_AUTH_EXPIRED" to "Phiên nhà cung cấp trong 9Router đã hết hạn. Cần đăng nhập lại nhà cung cấp.",
        "PROVIDER_ERROR" to "9Router chưa xử lý được yêu cầu. Kiểm tra model và kết nối nhà cung cấp.",
        "PROVIDER_TIMEOUT" to "AI phản hồi quá lâu. Bạn có thể phân tích lại.", "PROVIDER_RATE_LIMITED" to "Dịch vụ AI đang giới hạn lượt gọi. Vui lòng thử lại sau.",
        "PROVIDER_INCOMPLETE" to "AI chưa trả kết quả đầy đủ.", "PROVIDER_BAD_RESPONSE" to "Kết quả AI chưa hợp lệ.",
        "EVIDENCE_REFERENCE_INVALID" to "Nhận định chưa có bằng chứng hợp lệ.", "BUDGET_EXHAUSTED" to "Điều tra đã hết thời gian.",
        "CONTEXT_CHANGED" to "Trạng thái triển khai đã thay đổi.", "EMULATOR_UNAVAILABLE" to "Chưa đọc được Emulator. Báo cáo chỉ dùng các bằng chứng đã có.",
        "LOGS_UNAVAILABLE" to "Chưa thu được log ứng dụng trong khoảng thời gian kiểm tra.",
        "RUNTIME_CONTEXT_MISMATCH" to "Ứng dụng đang cài khác bản cần điều tra. Log hiện tại không được gán cho bản cũ.",
        "TOKEN_BUDGET_EXHAUSTED" to "Đã đạt giới hạn phân tích cho lần điều tra này.", "TOOL_BUDGET_EXHAUSTED" to "Đã đạt giới hạn đọc bằng chứng.")
    private val agents = listOf("APK_ENVIRONMENT" to "APK & môi trường", "LOG_HISTORY" to "Log & lịch sử", "REVIEWER" to "Tổng hợp")

    fun bind(fragment: Fragment, view: View) {
        val id = fragment.arguments?.getString("deployment_id") ?: return
        val container = (fragment.requireActivity().application as ReleasePassApplication).container
        val vm = ViewModelProvider(fragment, container.investigationFactory(id))[InvestigationViewModel::class.java]
        val input = view.findViewById<TextInputEditText>(R.id.inv_description)
        input.setText(vm.state.value.description); input.doAfterTextChanged { if (it.toString() != vm.state.value.description) vm.describe(it.toString()) }
        view.findViewById<View>(R.id.inv_start).setOnClickListener { vm.start() }
        view.findViewById<View>(R.id.inv_cancel).setOnClickListener { vm.cancel() }
        fragment.viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            var resumed = false
            override fun onResume(owner: LifecycleOwner) { if (resumed) vm.refresh(); resumed = true }
        })
        fragment.viewLifecycleOwner.lifecycleScope.launch { fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { s ->
            val c = view.context; val page = s.page; val item = s.latest
            view.findViewById<View>(R.id.inv_loading).isVisible = s.loading || s.busy || item?.active == true
            view.findViewById<TextView>(R.id.inv_context).text = page?.context?.let { c.getString(R.string.inv_context, it.packageName, it.versionName, it.versionCode, it.deviceName) }.orEmpty()
            view.findViewById<TextView>(R.id.inv_error).apply { isVisible = s.error != null; text = s.error?.let { LiveUiText.error(c, it) }.orEmpty() }
            view.findViewById<View>(R.id.inv_provider).isVisible = page?.providerReady == false
            view.findViewById<View>(R.id.inv_new).isVisible = page?.canCreate == true && item?.active != true
            view.findViewById<TextView>(R.id.inv_start).apply { setText(if (item == null) R.string.inv_start else R.string.inv_restart); isEnabled = s.canStart }
            view.findViewById<TextInputLayout>(R.id.inv_description_input).error = if (s.invalid) c.getString(R.string.inv_description_invalid) else null
            if (s.description.isEmpty() && input.text?.isNotEmpty() == true) input.setText("")
            view.findViewById<TextView>(R.id.inv_empty).apply {
                isVisible = page != null && item == null; setText(if (page?.canCreate == true) R.string.inv_empty else R.string.inv_read_only)
            }
            view.findViewById<View>(R.id.inv_case).isVisible = item != null
            if (item != null) renderCase(c, view, item, page!!.total)
        } } }
    }

    private fun renderCase(c: Context, view: View, item: InvestigationCase, total: Int) {
        view.findViewById<TextView>(R.id.inv_status).apply {
            text = statuses[item.status] ?: item.status
            val (bg, color) = when { item.status == "COMPLETED" -> R.drawable.bg_badge_teal to R.color.rp_teal; item.active -> R.drawable.bg_badge_violet to R.color.rp_violet
                else -> R.drawable.bg_badge_amber to R.color.rp_amber }
            setBackgroundResource(bg); setTextColor(ContextCompat.getColor(c, color))
        }
        view.findViewById<TextView>(R.id.inv_summary).text = item.report?.summary ?: c.getString(if (item.active) R.string.inv_working else R.string.inv_no_conclusion)
        view.findViewById<TextView>(R.id.inv_case_description).text = item.description
        view.findViewById<TextView>(R.id.inv_agents).text = agents.mapIndexed { index, (role, label) ->
            val run = item.agents.lastOrNull { it.role == role }
            val state = when { run?.status == "COMPLETED" -> "Hoàn tất"; run?.status == "RUNNING" -> "Đang phân tích"; run?.status == "FAILED" -> "Chưa hoàn tất"
                item.active -> "Đang chờ"; else -> "Chưa thực hiện" }
            "${index + 1}. $label · $state"
        }.joinToString("\n")
        val issue = listOfNotNull(item.errorCode?.let { issues[it] ?: c.getString(R.string.inv_issue_generic) }, c.getString(R.string.inv_context_changed).takeIf { item.contextChanged })
        view.findViewById<TextView>(R.id.inv_issue).apply { isVisible = issue.isNotEmpty(); text = issue.joinToString("\n") }
        view.findViewById<TextView>(R.id.inv_report).apply {
            val report = item.report; isVisible = report != null
            text = report?.let { r -> SpannableStringBuilder().apply {
                fun section(title: Int, lines: List<String>) { if (lines.isEmpty()) return
                    if (isNotEmpty()) append("\n\n"); inSpans(StyleSpan(Typeface.BOLD)) { append(c.getString(title)) }
                    lines.forEach { append("\n• ").append(it) } }
                section(R.string.inv_facts, r.facts.map { it.text }); section(R.string.inv_hypotheses, r.hypotheses.map { it.text })
                section(R.string.inv_missing, r.missing); section(R.string.inv_recommendations, r.recommendations)
            } }
        }
        view.findViewById<TextView>(R.id.inv_updated).text = c.getString(R.string.inv_updated, DeploymentText.time(item.updatedAt), total)
        view.findViewById<View>(R.id.inv_cancel).isVisible = item.canCancel
    }
}
