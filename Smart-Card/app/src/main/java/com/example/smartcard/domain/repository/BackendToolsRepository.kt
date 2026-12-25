package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*
import java.io.File

interface BackendToolsRepository {
    suspend fun load(scope:AccountScope,projectId:String?,tool:BackendTool,reference:String?,cursor:String?=null):AppResult<BackendDirectory>
    suspend fun execute(scope:AccountScope,projectId:String?,tool:BackendTool,directory:BackendDirectory,request:BackendRequest,key:String):AppResult<BackendOutcome>
    suspend fun inspect(scope:AccountScope,projectId:String?,tool:BackendTool,record:BackendRecord,cursor:String?=null):AppResult<BackendOutcome>
    suspend fun artifact(scope:AccountScope,projectId:String,record:BackendRecord,file:File):AppResult<Unit>
    suspend fun csv(scope:AccountScope,projectId:String,file:File):AppResult<Unit>
    suspend fun photo(scope:AccountScope,cardId:String):AppResult<ByteArray>
    suspend fun verification(scope:AccountScope,projectId:String,requestId:String,file:File,key:String):AppResult<BackendOutcome>
    fun evidence(action:BackendAction,body:String):AppResult<String>
}
