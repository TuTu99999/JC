package com.releasepass.demo;

import android.content.Context;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** Native Android HTTP client. Every operation uses the existing role-scoped API. */
public final class DemoClient {
    public static DemoClient active;
    public final JSONObject config;
    public JSONObject registry = new JSONObject();
    public JSONObject info = new JSONObject();
    public JSONObject storage = new JSONObject();
    public JSONObject profile = new JSONObject();
    public JSONObject history = new JSONObject();
    public JSONObject deviceHistory = new JSONObject();
    public JSONArray receipts = new JSONArray();
    public JSONArray artifacts = new JSONArray();
    public JSONObject selectedRequest;
    public JSONObject selectedApproval;
    public JSONObject challenge;
    public JSONObject job;
    public String demoPin;
    public boolean connected;
    public boolean authenticated;

    public static final class ApiError extends Exception {
        public final String code;
        public final JSONObject detail;
        ApiError(String code, JSONObject detail) {
            super(code);
            this.code = code;
            this.detail = detail;
        }
    }

    public static DemoClient load(Context context) throws Exception {
        if (active != null) return active;
        File file = new File(context.getFilesDir(), "launch.json");
        if (!file.exists()) throw new Exception("Mở app bằng scripts/open_android.py để cấp phiên demo.");
        JSONObject config;
        try (InputStream input = new FileInputStream(file)) {
            config = new JSONObject(new String(readBytes(input), StandardCharsets.UTF_8));
        }
        String pin = config.optString("pin", "");
        config.remove("pin");
        // The import file is app-private. Remove the demo PIN immediately after loading.
        try (OutputStream output = new FileOutputStream(file)) {
            output.write(config.toString().getBytes(StandardCharsets.UTF_8));
        }
        active = new DemoClient(config, pin);
        return active;
    }

    private DemoClient(JSONObject config, String pin) throws JSONException {
        this.config = config;
        this.demoPin = pin;
        this.artifacts = config.getJSONArray("artifacts");
    }

    public static JSONObject object(Object... values) throws JSONException {
        JSONObject result = new JSONObject();
        for (int index = 0; index < values.length; index += 2) result.put((String) values[index], values[index + 1]);
        return result;
    }

    private static byte[] readBytes(InputStream input) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int count;
        while ((count = input.read(buffer)) != -1) {
            if (bytes.size() + count > 8 * 1024 * 1024) throw new Exception("RESPONSE_TOO_LARGE");
            bytes.write(buffer, 0, count);
        }
        return bytes.toByteArray();
    }

    private HttpURLConnection connection(String role, String path, String method, boolean bridge) throws Exception {
        URL url = new URL("http://127.0.0.1:" + (bridge ? "8765" : "8000") + path);
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();
        connection.setConnectTimeout(10000);
        connection.setReadTimeout(path.endsWith("/run") ? 240000 : 30000);
        connection.setInstanceFollowRedirects(false);
        connection.setRequestMethod(method);
        connection.setRequestProperty("Authorization", "Bearer " + config.getJSONObject("tokens").getString(role));
        connection.setRequestProperty("Accept", "application/json");
        if (bridge) connection.setRequestProperty("X-Bridge-Token", config.getString("pairing"));
        if (!method.equals("GET")) connection.setRequestProperty("Idempotency-Key", UUID.randomUUID().toString());
        return connection;
    }

    private Object response(HttpURLConnection connection) throws Exception {
        try {
            int status = connection.getResponseCode();
            InputStream stream = status < 400 ? connection.getInputStream() : connection.getErrorStream();
            String text;
            if (stream == null) text = "{}";
            else try (InputStream input = stream) { text = new String(readBytes(input), StandardCharsets.UTF_8); }
            if (status < 200 || status >= 300) {
                JSONObject detail = new JSONObject(text).optJSONObject("detail");
                if (detail == null) detail = object("code", "HTTP_" + status);
                throw new ApiError(detail.optString("code", "HTTP_" + status), detail);
            }
            return text.trim().startsWith("[") ? new JSONArray(text) : new JSONObject(text);
        } finally {
            connection.disconnect();
        }
    }

    public Object call(String role, String path, String method, JSONObject body, boolean bridge) throws Exception {
        HttpURLConnection connection = connection(role, path, method, bridge);
        try {
            if (body != null) {
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                connection.setDoOutput(true);
                connection.setFixedLengthStreamingMode(bytes.length);
                connection.setRequestProperty("Content-Type", "application/json");
                try (OutputStream output = connection.getOutputStream()) { output.write(bytes); }
            }
            return response(connection);
        } finally {
            connection.disconnect();
        }
    }

    public JSONObject api(String role, String path, String method, JSONObject body) throws Exception {
        return (JSONObject) call(role, path, method, body, false);
    }

    public JSONObject card(String path, String method, JSONObject body) throws Exception {
        try {
            return (JSONObject) call("approver", path, method, body, true);
        } catch (ApiError error) {
            if (error.code.equals("BRIDGE_SESSION_MISMATCH") || error.code.equals("CARD_RESET") || error.code.equals("CARD_SESSION_EXPIRED")) {
                connected = false;
                authenticated = false;
            }
            throw error;
        }
    }

    public JSONObject health() throws Exception {
        JSONObject result = object("backend", api("approver", "/health", "GET", null),
                                   "bridge", card("/health", "GET", null));
        refresh();
        return result;
    }

    public void refresh() throws Exception {
        registry = api("approver", "/cards/" + config.getString("card_id"), "GET", null);
        if (challenge != null && (registry.optBoolean("pin_change_required") || registry.getString("key_status").equals("EXPIRED")
                || challenge.getJSONObject("descriptor").getInt("key_version") != registry.getInt("key_version"))) challenge = null;
        history = api("auditor", "/projects/" + config.getString("project_id") + "/history", "GET", null);
        deviceHistory = api("auditor", "/devices/" + config.getJSONObject("device").getString("id") + "/deployments", "GET", null);
        if (selectedRequest != null) selectRequest(selectedRequest.getString("id"), false);
        if (job != null) job = api("operator", "/deployments/" + job.getString("id"), "GET", null);
    }

    public void connect() throws Exception {
        info = card("/connect", "POST", object("reader", config.getString("reader")));
        connected = true;
        authenticated = false;
        if (!info.getString("card_id").equals(config.getString("card_id"))) {
            disconnect();
            throw new Exception("Thẻ đang chạy khác thẻ demo. Mở lại launcher để cập nhật.");
        }
        storage = card("/storage", "GET", null);
        refresh();
    }

    public void disconnect() throws Exception {
        card("/disconnect", "POST", null);
        connected = false;
        authenticated = false;
    }

    public JSONObject verify(String pin) throws Exception {
        requirePinFormat(pin);
        JSONObject result = card("/verify-pin", "POST", object("pin", pin));
        authenticated = result.optBoolean("verified");
        info = card("/session", "GET", null);
        refresh();
        if (result.optBoolean("key_rotated")) challenge = null;
        return result;
    }

    public void readProfile(String pin) throws Exception {
        JSONObject result = verify(pin);
        if (result.optBoolean("pin_change_required")) throw new ApiError("PIN_CHANGE_REQUIRED", result);
        profile = card("/profile", "GET", null).getJSONObject("profile");
        JSONObject records = card("/receipts?offset=0&limit=32", "GET", null);
        receipts = records.getJSONArray("receipts");
        storage = card("/storage", "GET", null);
    }

    public void saveProfile(String name, String email, String department) throws Exception {
        profile = card("/profile", "POST", object("display_name", name, "email", email, "department", department)).getJSONObject("profile");
        card("/profile/sync", "POST", null);
    }

    public void changePin(String oldPin, String newPin) throws Exception {
        requirePinFormat(oldPin);
        requirePinFormat(newPin);
        if (oldPin.equals(newPin)) throw new ApiError("PIN_REUSED", new JSONObject());
        try {
            card("/change-pin", "POST", object("old_pin", oldPin, "new_pin", newPin));
        } catch (ApiError error) {
            if (error.detail.optBoolean("pin_changed")) demoPin = newPin;
            throw error;
        } finally {
            connected = false;
            authenticated = false;
        }
        demoPin = newPin;
        refresh();
    }

    public void recoverReceipt(int index) throws Exception {
        card("/decisions/complete", "POST", object("receipt_index", index));
        refresh();
    }

    public void selectRequest(String id, boolean resetChallenge) throws Exception {
        if (resetChallenge) challenge = null;
        JSONArray requests = history.getJSONArray("requests");
        for (int index = 0; index < requests.length(); index++) {
            JSONObject request = requests.getJSONObject(index);
            if (request.getString("id").equals(id)) selectedRequest = request;
        }
        selectedApproval = null;
        JSONArray approvals = history.getJSONArray("approvals");
        for (int index = 0; index < approvals.length(); index++) {
            JSONObject approval = approvals.getJSONObject(index);
            if (approval.getString("request_id").equals(id) && (selectedApproval == null
                    || approval.getInt("revision") > selectedApproval.getInt("revision")
                    || approval.getInt("revision") == selectedApproval.getInt("revision")
                       && approval.getLong("received_at") >= selectedApproval.getLong("received_at"))) selectedApproval = approval;
        }
        if (resetChallenge) job = null;
    }

    private void submit(JSONObject request) throws Exception {
        selectedRequest = request;
        selectedApproval = null;
        job = null;
        challenge = null;
        selectedRequest = api("developer", "/release-requests/" + request.getString("id") + "/submit", "POST", object("revision", request.getInt("revision")));
        refresh();
    }

    public void createRelease(String artifactId, String reason) throws Exception {
        JSONObject device = config.getJSONObject("device");
        JSONObject request = api("developer", "/release-requests", "POST", object(
            "project_id", config.getString("project_id"), "artifact_id", artifactId,
            "environment_id", device.getString("environment_id"), "device_id", device.getString("id"),
            "approver_id", config.getJSONObject("users").getString("approver"), "reason", reason));
        submit(request);
    }

    public void transition(String action, String reason) throws Exception {
        String role = action.equals("reject") ? "approver" : "developer";
        JSONObject body = object("revision", selectedRequest.getInt("revision"));
        if (action.equals("reject")) body.put("reason", reason);
        api(role, "/release-requests/" + selectedRequest.getString("id") + "/" + action, "POST", body);
        challenge = null;
        refresh();
    }

    public void createChallenge() throws Exception {
        challenge = api("approver", "/release-requests/" + selectedRequest.getString("id") + "/signing-challenges", "POST",
                        object("revision", selectedRequest.getInt("revision"), "card_id", config.getString("card_id")));
    }

    public void createRevocation(String reason) throws Exception {
        challenge = api("approver", "/approvals/" + selectedApproval.getString("id") + "/revocation-challenges", "POST",
                        object("card_id", config.getString("card_id"), "reason", reason));
    }

    public void sign(String pin) throws Exception {
        requirePinFormat(pin);
        if (challenge == null) throw new Exception("Lấy bản mô tả mới trước khi ký.");
        card("/decisions/sign", "POST", object("challenge_id", challenge.getString("id"), "pin", pin));
        challenge = null;
        refresh();
    }

    public void prepare() throws Exception {
        job = api("operator", "/deployments/prepare", "POST", object("approval_id", selectedApproval.getString("id"), "runner_id", config.getString("runner_id")));
    }

    public JSONObject runJob() throws Exception {
        if (job == null) throw new Exception("Chọn hoặc chuẩn bị job trước khi chạy.");
        job = (JSONObject) call("operator", "/deployments/" + job.getString("id") + "/run", "POST", null, true);
        refresh();
        return job;
    }

    public void chooseJob(JSONObject selected) throws Exception {
        selectRequest(selected.getString("request_id"), true);
        job = selected;
    }

    public void rollback(String deploymentId, String reason) throws Exception {
        submit(api("developer", "/rollback-requests", "POST", object("target_deployment_id", deploymentId,
                   "approver_id", config.getJSONObject("users").getString("approver"), "reason", reason)));
    }

    public void emergencyRevoke(String reason) throws Exception {
        api("admin", "/approvals/" + selectedApproval.getString("id") + "/emergency-revoke", "POST", object("reason", reason));
        refresh();
    }

    public void savePolicy(boolean pinPolicy, int days) throws Exception {
        if (days < 1 || days > 365) throw new Exception("Chọn chu kỳ từ 1 đến 365 ngày.");
        api("admin", "/cards/" + config.getString("card_id") + (pinPolicy ? "/pin-policy" : "/rotation-policy"), "POST",
            object(pinPolicy ? "pin_validity_days" : "key_validity_days", days));
        refresh();
    }

    public void upload(InputStream input) throws Exception {
        HttpURLConnection connection = connection("developer", "/artifacts?project_id=" + config.getString("project_id"), "POST", false);
        connection.setDoOutput(true);
        connection.setChunkedStreamingMode(65536);
        connection.setRequestProperty("Content-Type", "application/octet-stream");
        try {
            try (OutputStream output = connection.getOutputStream()) {
                byte[] buffer = new byte[65536];
                int count;
                long size = 0;
                while ((count = input.read(buffer)) != -1) {
                    size += count;
                    if (size > 100 * 1024 * 1024) throw new Exception("APK_TOO_LARGE");
                    output.write(buffer, 0, count);
                }
            }
            response(connection);
            artifacts = (JSONArray) call("developer", "/artifacts?project_id=" + config.getString("project_id"), "GET", null, false);
        } finally {
            connection.disconnect();
        }
    }

    public void logout(Context context) throws Exception {
        if (connected) disconnect();
        JSONObject tokens = config.getJSONObject("tokens");
        java.util.Iterator<String> roles = tokens.keys();
        while (roles.hasNext()) api(roles.next(), "/auth/logout", "POST", null);
        demoPin = "";
        new File(context.getFilesDir(), "launch.json").delete();
        active = null;
    }

    public static void requirePinFormat(String pin) throws Exception {
        if (!pin.matches("[0-9]{6,12}")) throw new Exception("PIN cần có 6–12 chữ số.");
    }
}
