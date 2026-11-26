/** Native Oracle simulator client. Installs once; subsequent sessions only send APDUs. */
import java.io.*;
import java.net.InetSocketAddress;
import java.util.*;
import java.util.logging.*;
import javax.smartcardio.*;
import com.oracle.javacard.ams.*;
import com.oracle.javacard.ams.config.CAPFile;

public final class OracleCard {
    public static void main(String[] args)throws Exception {
        PrintStream wire=System.out;System.setOut(System.err);
        Logger.getLogger("").setLevel(Level.WARNING);
        CardTerminal terminal=TerminalFactory.getInstance("SocketCardTerminalFactoryType",
            List.of(new InetSocketAddress("127.0.0.1",Integer.parseInt(args[0]))),
            "SocketCardTerminalProvider").terminals().list().get(0);
        Card card=terminal.connect("*");
        try {
            if(args.length==3){
                Properties props=new Properties();
                try(InputStream input=new FileInputStream(args[1])){props.load(input);}
                AMService ams=AMServiceFactory.getInstance("GP2.2");ams.setProperties(props);
                AMSession deploy=ams.openSession("aid:A000000151000000")
                    .load("aid:F052454C50415353",CAPFile.from(args[2]).getBytes())
                    .install("aid:F052454C50415353","aid:F052454C5041535301","aid:F052454C5041535301")
                    .install("aid:F052454C50415353","aid:F052454C5041535302","aid:F052454C5041535302")
                    .close();
                for(ResponseAPDU response:deploy.run(card.getBasicChannel()))
                    if(response.getSW()!=0x9000)throw new IllegalStateException("Installation rejected: "+Integer.toHexString(response.getSW()));
            }
            wire.println("READY");wire.flush();
            BufferedReader input=new BufferedReader(new InputStreamReader(System.in));String line;
            while((line=input.readLine())!=null){
                if(line.equals("QUIT"))break;
                if(line.equals("RESET")){
                    card.disconnect(true);card=terminal.connect("*");wire.println("OK");
                }else {
                    ResponseAPDU response=card.getBasicChannel().transmit(new CommandAPDU(HexFormat.of().parseHex(line)));
                    wire.println(HexFormat.of().formatHex(response.getBytes()));
                }
                wire.flush();
            }
        }finally{card.disconnect(true);}
    }
}
