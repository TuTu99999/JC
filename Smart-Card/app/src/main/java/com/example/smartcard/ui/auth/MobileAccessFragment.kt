package com.example.smartcard.ui.auth

import android.os.Bundle
import android.view.View
import androidx.fragment.app.Fragment
import com.example.smartcard.MainActivity
import com.example.smartcard.R

/** A global web Admin flag never becomes a mobile project role. */
class MobileAccessFragment : Fragment(R.layout.fragment_mobile_access) {
    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val model = (requireActivity() as MainActivity).workspaceModel
        view.findViewById<View>(R.id.mobile_access_refresh).setOnClickListener { model.refresh() }
        view.findViewById<View>(R.id.mobile_access_logout).setOnClickListener { model.logout() }
    }
}
