package com.example.smartcard

import com.example.smartcard.domain.model.*
import org.junit.Assert.*
import org.junit.Test

class BackendPickerSelectionsTest {
    private val original=BackendSelection(AccountScope(1,"owner"),"project","grant")
    @Test fun pickerResultIsSingleUseAndBoundToOriginalAccountProjectAndObject() {
        for(changed in listOf(original.copy(scope=AccountScope(2,"owner")),original.copy(scope=AccountScope(1,"other")),original.copy(projectId="other"),original.copy(resourceId="other"))) {
            val choices=BackendPickerSelections();choices.begin("export",original)
            assertFalse(choices.consume("export",changed));assertFalse(choices.consume("export",original))
        }
        val choices=BackendPickerSelections();choices.begin("proof",original)
        assertTrue(choices.consume("proof",original));assertFalse(choices.consume("proof",original))
    }
    @Test fun lostScopeDropsPendingSafHandoffWithoutConsumingAnotherKindOfPicker() {
        val choices=BackendPickerSelections();choices.begin("export",original)
        assertFalse(choices.consume("proof",original));assertTrue(choices.consume("export",original))
        choices.begin("export",original);choices.clear();assertFalse(choices.consume("export",original))
    }
}
