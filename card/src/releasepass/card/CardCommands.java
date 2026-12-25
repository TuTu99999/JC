package releasepass.card;

/** APDU instruction map and transport policy; contains no card state. */
final class CardCommands {
    static final byte CLA = (byte) 0x80;

    static final byte BEGIN_PIN_RESET = 0x77;
    static final byte RESET_PIN = 0x78;
    static final byte BEGIN_PIN_UNLOCK = 0x7B;
    static final byte UNLOCK_PIN = 0x7C;
    static final byte UNLOCK_SUPPORT = 0x7D;

    static final byte GET_INFO = 0x10;
    static final byte GET_PUBLIC_KEY = 0x11;
    static final byte GET_ENROLLMENT_PROOF = 0x12;
    static final byte GET_STORAGE_INFO = 0x13;
    static final byte GET_PIN_GENERATION = 0x14;
    static final byte GET_PROTOCOL_VERSION = 0x15;
    static final byte GET_CAPABILITIES = 0x16;

    static final byte VERIFY_PIN = 0x20;
    static final byte LOGOUT = 0x21;
    static final byte CHANGE_PIN = 0x22;
    static final byte AUTHENTICATE = 0x23;
    static final byte READ_PROFILE = 0x30;
    static final byte UPDATE_PROFILE = 0x31;

    static final byte SIGN_DECISION = 0x40;
    static final byte LIST_RECEIPTS = 0x41;
    static final byte READ_RECEIPT = 0x42;
    static final byte ARCHIVE_RECEIPTS = 0x43;
    static final byte GET_QUOTA = 0x50;
    static final byte BEGIN_QUOTA_CLAIM = 0x51;
    static final byte CLAIM_QUOTA = 0x52;
    static final byte GET_CACHED_GRANT = 0x53;

    static final byte GET_PHOTO_META = 0x60;
    static final byte BEGIN_PHOTO = 0x61;
    static final byte WRITE_PHOTO_CHUNK = 0x62;
    static final byte COMMIT_PHOTO = 0x63;
    static final byte READ_PHOTO_CHUNK = 0x64;
    static final byte ABORT_PHOTO = 0x65;

    static final byte PERSONALIZE = 0x70;
    static final byte ROTATE_KEY = 0x71;
    static final byte GET_ROTATION_PROOF = 0x72;
    static final byte PROVE_PIN_STATE = 0x74;
    static final byte GET_ONLINE_CHALLENGE = 0x75;
    static final byte ACCEPT_ONLINE_GRANT = 0x76;

    private CardCommands() {
    }

    static boolean supportsEncodedPayload(byte instruction) {
        return instruction == RESET_PIN || instruction == UNLOCK_PIN || instruction == (byte)0x7A || instruction == UPDATE_PROFILE || instruction == SIGN_DECISION || instruction == PERSONALIZE
                || instruction == CLAIM_QUOTA || instruction == WRITE_PHOTO_CHUNK;
    }

    static boolean requiresEmptyPayload(byte instruction) {
        switch (instruction) {
        case GET_INFO:
        case GET_PUBLIC_KEY:
        case GET_ENROLLMENT_PROOF:
        case GET_STORAGE_INFO:
        case GET_PIN_GENERATION:
        case GET_PROTOCOL_VERSION:
        case GET_CAPABILITIES:
        case LOGOUT:
        case READ_PROFILE:
        case GET_ROTATION_PROOF:
        case GET_ONLINE_CHALLENGE:
            return true;
        default:
            return false;
        }
    }

    static boolean requiresOnlineGrant(byte instruction) {
        return instruction == READ_PROFILE || instruction == UPDATE_PROFILE || instruction == SIGN_DECISION
                || instruction == LIST_RECEIPTS || instruction == READ_RECEIPT
                || instruction == ARCHIVE_RECEIPTS
                || (instruction >= GET_QUOTA && instruction <= GET_CACHED_GRANT)
                || (instruction >= GET_PHOTO_META && instruction <= ABORT_PHOTO);
    }
}
