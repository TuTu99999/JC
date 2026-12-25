package com.example.smartcard.data.repository

import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.WorkSummaryRepository
import org.json.JSONObject

class DefaultWorkSummaryRepository(private val client: BackendClient, private val access: ProjectAccess): WorkSummaryRepository {
    override suspend fun get(scope: ProjectScope) = access.execute(scope) { lease ->
        val row=JSONObject(client.call(lease.serverUrl,"/projects/${apiId(scope.projectId)}/work-summary",token=lease.token))
        fun count(j:JSONObject,key:String)=j.getInt(key).also { require(it>=0) }
        val own=row.getJSONObject("my_requests_by_status")
        val jobs=row.getJSONObject("deployments");val warnings=row.getJSONObject("card_warnings")
        WorkSummary(count(row,"assigned_to_me_pending"),own.keys().asSequence().associateWith { count(own,it) },
            count(jobs,"started"),count(jobs,"unknown"),count(warnings,"key"),count(warnings,"pin"))
    }
}
