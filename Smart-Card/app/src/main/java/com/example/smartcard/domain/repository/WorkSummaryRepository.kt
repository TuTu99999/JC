package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*

interface WorkSummaryRepository { suspend fun get(scope: ProjectScope): AppResult<WorkSummary> }
