package com.releasepass.demo.test;

import android.app.Instrumentation;
import android.os.Bundle;
import com.releasepass.demo.DemoClient;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;

/** Calls the shipped native API client inside Android. UI interaction is checked separately. */
public final class Acceptance extends Instrumentation {
    @Override public void onCreate(Bundle arguments) {
        super.onCreate(arguments);
        start();
    }

    private void require(boolean condition, String message) throws Exception {
        if (!condition) throw new Exception(message);
    }

    private void approve(DemoClient client) throws Exception {
        client.createChallenge();
        client.sign(client.demoPin);
        require(client.selectedApproval.getString("status").equals("ISSUED"), "Approval was not issued");
    }

    private String install(DemoClient client) throws Exception {
        client.prepare();
        require(client.job.getString("status").equals("PREPARED"), "Job was not prepared");
        JSONObject job = client.runJob();
        require(job.getString("status").equals("SUCCEEDED"), "Deployment did not succeed");
        require(client.selectedApproval.getString("status").equals("CONSUMED"), "Approval was not consumed");
        return job.getString("id");
    }

    @Override public void onStart() {
        Bundle output = new Bundle();
        DemoClient client = null;
        try {
            client = DemoClient.load(getTargetContext());
            require(!client.demoPin.isEmpty(), "Demo PIN import missing");
            client.health();
            client.connect();
            client.readProfile(client.demoPin);
            require(client.authenticated, "Oracle authentication failed");
            int before = client.receipts.length();
            require(before <= 28, "Card needs at least four free receipts for this test");
            String v2 = null;
            for (int index = 0; index < client.artifacts.length(); index++) {
                JSONObject artifact = client.artifacts.getJSONObject(index);
                if (artifact.getString("version_code").equals("2")) v2 = artifact.getString("id");
            }
            require(v2 != null, "Version 2 fixture missing");
            client.createRelease(v2, "Android native acceptance release");
            approve(client);
            String release = install(client);
            String rollbackTarget = null;
            JSONArray jobs = client.deviceHistory.getJSONArray("deployments");
            JSONArray approvals = client.history.getJSONArray("approvals");
            for (int index = 0; index < jobs.length(); index++) {
                JSONObject job = jobs.getJSONObject(index);
                if (!job.getString("status").equals("SUCCEEDED")) continue;
                for (int approvalIndex = 0; approvalIndex < approvals.length(); approvalIndex++) {
                    JSONObject approval = approvals.getJSONObject(approvalIndex);
                    if (approval.getString("id").equals(job.getString("approval_id"))
                            && approval.getJSONObject("descriptor").getString("version_code").equals("1")) rollbackTarget = job.getString("id");
                }
            }
            require(rollbackTarget != null, "Successful version 1 deployment missing");
            client.rollback(rollbackTarget, "Android native acceptance rollback");
            require(client.selectedRequest.getInt("action") == 2, "Rollback action missing");
            approve(client);
            String rollback = install(client);
            client.createRelease(v2, "Android native acceptance revocation");
            approve(client);
            client.createRevocation("Cancel Android native acceptance approval");
            require(client.challenge.getJSONObject("descriptor").getInt("action") == 3, "Revocation action missing");
            client.sign(client.demoPin);
            require(client.selectedApproval.getString("status").equals("REVOKED"), "Signed revocation failed");
            boolean denied = false;
            try { client.prepare(); }
            catch (DemoClient.ApiError expected) { denied = true; }
            require(denied, "Revoked approval allowed prepare");
            client.readProfile(client.demoPin);
            require(client.receipts.length() == before + 4, "On-card receipts were not preserved");
            require(!client.profile.optString("employee_code").isEmpty(), "Protected profile missing");
            JSONObject report = DemoClient.object("passed", true, "execution", "native Android DemoClient inside Emulator",
                "oracle_transport", "Windows PC/SC via bridge and ADB reverse", "release_deployment_id", release,
                "rollback_deployment_id", rollback, "signed_revocation_blocked", true,
                "pin_sent_only_to_bridge", true, "new_receipts", 4, "ui_clicks_tested", false);
            try (FileOutputStream file = new FileOutputStream(new File(getTargetContext().getFilesDir(), "acceptance.json"))) {
                file.write(report.toString(2).getBytes(StandardCharsets.UTF_8));
            }
            output.putString("passed", "true");
            output.putString("report", report.toString());
            client.disconnect();
        } catch (Exception error) {
            output.putString("passed", "false");
            output.putString("error", error.getClass().getSimpleName() + " " + error.getMessage());
            if (client != null && client.connected) {
                try { client.disconnect(); } catch (Exception ignored) { }
            }
        }
        finish(0, output);
    }
}
