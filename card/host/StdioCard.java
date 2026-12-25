import com.licel.jcardsim.base.SimulatorRuntime;
import com.licel.jcardsim.smartcardio.CardSimulator;
import com.licel.jcardsim.utils.AIDUtil;
import java.io.*;
import java.util.HexFormat;
import java.lang.reflect.*;
/** Test-only subprocess transport; explicitly not Windows PC/SC. */
public final class StdioCard {
    private static final class TestRuntime extends SimulatorRuntime {
        Object applet() { return getApplet(AIDUtil.create("F052454C5041535301")); }
    }
    private static Object field(Object object,String name)throws Exception {
        Field field=object.getClass().getDeclaredField(name); field.setAccessible(true); return field.get(object);
    }
    private static Object invoke(Object object,String name,Class<?>[] types,Object... arguments)throws Exception {
        Method method=object.getClass().getDeclaredMethod(name,types); method.setAccessible(true); return method.invoke(object,arguments);
    }
    private static String inspect(TestRuntime runtime,String line)throws Exception {
        String[] parts=line.split(" ");
        Object records=field(runtime.applet(),"records");
        if(parts[0].equals("KEY_STATE")) {
            String[] names={"enc","mac","wrapEnc","wrapMac"};
            StringBuilder json=new StringBuilder("{");
            for(int i=0;i<names.length;i++) {
                if(i>0)json.append(",");
                json.append('"').append(names[i]).append("\":").append(((javacard.security.Key)field(records,names[i])).isInitialized());
            }
            json.append(",\"workspace_transient\":").append(javacard.framework.JCSystem.isTransient(field(records,"kdf"))!=0);
            return json.append("}").toString();
        }
        if(parts[0].equals("TAMPER_CAPSULE")) {
            ((byte[])field(records,"pinCapsules"))[Integer.parseInt(parts[1])]^=1;
            return "OK";
        }
        if(parts[0].equals("PREPARE_PIN")) {
            byte[] pin=HexFormat.of().parseHex(parts[1]);
            invoke(records,"preparePinChange",new Class<?>[]{byte[].class,short.class,short.class},pin,(short)0,(short)pin.length);
            return "OK";
        }
        short index=Short.parseShort(parts[1]);
        byte[] active=(byte[])field(records,"active");
        byte[] bank=(byte[])invoke(records,"bank",new Class<?>[]{short.class,byte.class},index,active[index]);
        short offset=(Short)invoke(records,"offset",new Class<?>[]{short.class},index);
        if(parts[0].equals("TAMPER")) { bank[offset+Integer.parseInt(parts[2])]^=1; return "OK"; }
        int size=index==0?576:1088;
        HexFormat hex=HexFormat.of();
        String capsules="";
        try {capsules=hex.formatHex((byte[])field(records,"pinCapsules"));}catch(NoSuchFieldException legacy){}
        int model=capsules.isEmpty()?0:2;
        try {model=((Byte)field(records,"KEY_MODEL")).intValue();}catch(NoSuchFieldException legacy){}
        return "{\"key_model\":"+model+",\"pin_capsules\":\""+capsules+"\",\"record\":\""+hex.formatHex(bank,offset,offset+size)+"\",\"secret\":\""
            +hex.formatHex((byte[])field(records,"secret"))+"\",\"salts\":\""
            +hex.formatHex((byte[])field(records,"salts"))+"\",\"salt_slot\":"+field(records,"saltSlot")+"}";
    }
    public static void main(String[] args) throws Exception {
        PrintStream wireOut=System.out;
        System.setOut(System.err); // jCardSim logs algorithms to stdout; keep the wire channel clean.
        TestRuntime runtime=new TestRuntime();
        CardSimulator card=new CardSimulator(runtime);
        card.installApplet(AIDUtil.create("F052454C5041535301"),releasepass.card.ReleasePassApplet.class);
        card.installApplet(AIDUtil.create("F052454C5041535302"),releasepass.card.CapabilityApplet.class);
        BufferedReader input=new BufferedReader(new InputStreamReader(System.in));
        for(String line;(line=input.readLine())!=null;){
            if(line.equals("RESET")){card.reset();wireOut.println("OK");}
            else if(line.equals("KEY_STATE") || line.startsWith("TAMPER_CAPSULE ") || line.startsWith("DUMP ") || line.startsWith("TAMPER ") || line.startsWith("PREPARE_PIN ")) {
                // These commands exist only in this host test harness, never in a CAP or bridge API.
                wireOut.println(inspect(runtime,line));
            }
            else wireOut.println(HexFormat.of().formatHex(card.transmitCommand(HexFormat.of().parseHex(line))));
            wireOut.flush();
        }
    }
}
