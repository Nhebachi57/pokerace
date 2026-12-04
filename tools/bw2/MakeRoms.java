// Makes N randomized ROMs from one base ROM and one Universal Pokemon Randomizer 1.7.2 settings
// file (.rnqs), as its window does (RandomizerGUI: Settings.read, the custom names, a handler made
// with RandomSource's Random, a fresh seed each time). 1.7.2 has no command line.
// Usage: MakeRoms SETTINGS.rnqs ROMS_DIR NAME_PART OUT_DIR PREFIX COUNT LOG_DIR
//   the base ROM is the .nds of ROMS_DIR whose name holds NAME_PART (paths kept ASCII on purpose:
//   Windows passes accents badly to Java). Run with Java 8: 11 and later lack javax.xml.bind,
//   which Settings uses. For the race's ROMs of 22 November 2026 (docs/multiplayer.md):
//     javac --release 8 -cp randomizer.jar MakeRoms.java
//     java -Xmx3g -cp "randomizer.jar;." MakeRoms b2v2.rnqs ROMS "Black Version 2" OUT "Noir 2 v2 random" 15 LOGS
//   The logs tell every Pokemon of the ROM: keep them away from the players.
import com.dabomstew.pkrandom.CustomNamesSet;
import com.dabomstew.pkrandom.FileFunctions;
import com.dabomstew.pkrandom.RandomSource;
import com.dabomstew.pkrandom.Randomizer;
import com.dabomstew.pkrandom.Settings;
import com.dabomstew.pkrandom.romhandlers.Gen5RomHandler;
import com.dabomstew.pkrandom.romhandlers.RomHandler;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintStream;
import java.io.PrintWriter;

public class MakeRoms {
    public static void main(String[] a) throws Exception {
        String rnqs = a[0], part = a[2], prefix = a[4];
        File romsDir = new File(a[1]), outDir = new File(a[3]), logDir = new File(a[6]);
        int count = Integer.parseInt(a[5]);
        File base = null;
        for (File f : romsDir.listFiles()) {
            if (f.getName().endsWith(".nds") && f.getName().contains(part)) {
                if (base != null) throw new IOException("two base ROMs hold " + part);
                base = f;
            }
        }
        if (base == null) throw new IOException("no base ROM holds " + part + " in " + romsDir);
        outDir.mkdirs();
        logDir.mkdirs();
        CustomNamesSet names = FileFunctions.getCustomNames();
        try (PrintWriter seeds = new PrintWriter(new FileWriter(new File(outDir, "seeds.txt"), true))) {
            for (int i = 1; i <= count; i++) {
                File out = new File(outDir, prefix + " " + i + ".nds");
                if (out.exists()) {  // (never overwritten: run again to finish an interrupted batch)
                    System.out.println("kept " + out.getName());
                    continue;
                }
                Settings settings;
                try (FileInputStream in = new FileInputStream(rnqs)) {
                    settings = Settings.read(in);
                }
                settings.setCustomNames(names);
                File logFile = new File(logDir, prefix + " " + i + ".log");
                try (PrintStream log = new PrintStream(new FileOutputStream(logFile), false, "UTF-8")) {
                    RomHandler rom = new Gen5RomHandler.Factory().create(RandomSource.instance(), log);
                    if (!rom.loadRom(base.getAbsolutePath())) throw new IOException("cannot load " + base);
                    settings.tweakForRom(rom);
                    long seed = RandomSource.pickSeed();
                    new Randomizer(settings, rom).randomize(out.getAbsolutePath(), log, seed);
                    seeds.println(out.getName() + " " + seed);
                    seeds.flush();
                    System.out.println("made " + out.getName() + " (" + rom.getROMName() + ", seed " + seed + ")");
                }
            }
        }
    }
}
