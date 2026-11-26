import com.android.apksig.ApkVerifier;
import com.android.apksig.apk.ApkUtils;
import com.android.apksig.internal.apk.AndroidBinXmlParser;
import com.android.apksig.util.DataSources;
import java.io.File;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.HexFormat;

/** Uses the Android SDK's own APK verifier and binary manifest parser. */
class InspectApk {
    public static void main(String[] args) throws Exception {
        File file = new File(args[0]);
        ApkVerifier.Result result = new ApkVerifier.Builder(file).build().verify();
        if (!result.isVerified() || result.getSignerCertificates().size() != 1) {
            throw new IllegalArgumentException("A valid single-signer APK is required");
        }
        try (RandomAccessFile input = new RandomAccessFile(file, "r")) {
            ByteBuffer manifest = ApkUtils.getAndroidManifest(DataSources.asDataSource(input));
            if (manifest.remaining() > 2097152) throw new IllegalArgumentException("Manifest too large");
            String packageName = ApkUtils.getPackageNameFromBinaryAndroidManifest(manifest.duplicate());
            long versionCode = ApkUtils.getLongVersionCodeFromBinaryAndroidManifest(manifest.duplicate());
            AndroidBinXmlParser parser = new AndroidBinXmlParser(manifest.duplicate());
            String versionName = null;
            int roots = 0;
            while (parser.getEventType() != AndroidBinXmlParser.EVENT_END_DOCUMENT) {
                if (parser.getEventType() == AndroidBinXmlParser.EVENT_START_ELEMENT
                        && parser.getDepth() == 1 && "manifest".equals(parser.getName())) {
                    roots++;
                    for (int index = 0; index < parser.getAttributeCount(); index++) {
                        if (parser.getAttributeNameResourceId(index) == 0x0101021c) {
                            if (versionName != null || parser.getAttributeValueType(index)
                                    != AndroidBinXmlParser.VALUE_TYPE_STRING) {
                                throw new IllegalArgumentException("A literal versionName is required");
                            }
                            versionName = parser.getAttributeStringValue(index);
                        }
                    }
                }
                parser.next();
            }
            if (roots != 1 || versionName == null || versionCode <= 0) {
                throw new IllegalArgumentException("Invalid APK version metadata");
            }
            Base64.Encoder encoder = Base64.getEncoder();
            System.out.println(encoder.encodeToString(packageName.getBytes(StandardCharsets.UTF_8)));
            System.out.println(encoder.encodeToString(versionName.getBytes(StandardCharsets.UTF_8)));
            System.out.println(versionCode);
            byte[] certificate = result.getSignerCertificates().get(0).getEncoded();
            System.out.println(HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(certificate)));
        }
    }
}
