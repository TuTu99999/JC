package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*

interface PersonalRepository {
    suspend fun profile(scope: AccountScope): AppResult<PersonalProfile>
    suspend fun save(scope: AccountScope, draft: ProfileDraft, key: String): AppResult<PersonalProfile>
    suspend fun photo(scope: AccountScope, expectedHash: String): AppResult<ByteArray>
    suspend fun uploadPhoto(scope: AccountScope, bytes: ByteArray, mime: String, version: Int, key: String): AppResult<PersonalProfile>
    suspend fun receipts(scope: AccountScope, cardId: String?, offset: Int): AppResult<ReceiptPage>
    suspend fun cards(scope: AccountScope): AppResult<List<ManagedCard>>
}
interface AdministrationRepository {
    suspend fun load(scope: AccountScope, projectId: String?, route: String): AppResult<Administration>
    suspend fun execute(scope: AccountScope, projectId: String?, data: Administration, command: AdminCommand, key: String): AppResult<Unit>
}
