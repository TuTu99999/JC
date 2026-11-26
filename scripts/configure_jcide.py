"""Configure the JCIDE 7.3 v2 project. Close JCIDE before running this file."""
from pathlib import Path
from copy import deepcopy
import os
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def configure():
    if os.name == 'nt':
        processes = subprocess.run(
            ['powershell.exe', '-NoProfile', '-Command',
             "Get-Process -Name JCIDE -ErrorAction SilentlyContinue | ForEach-Object { $_.ProcessName }; exit 0"],
            capture_output=True, text=True, errors='replace', check=True,
        ).stdout
        if 'jcide' in processes.lower():
            raise SystemExit('Close JCIDE first: it saves its in-memory project over external changes.')

    project = ROOT / 'card/ReleasePass.jcproj'
    tree = ET.parse(project)
    root = tree.getroot()
    root.set('version', '2')
    config = root.find('BuildPropertyConfig')
    if config is None:
        raise SystemExit('Expected a JCIDE version 2 project with BuildPropertyConfig.')
    sdk = ROOT / 'tools/JCIDE/SDK/Tools'
    kit = sdk / 'ChipPack/JAVACOS/lib/java_card_kit/305u3'
    api = kit / 'lib/api_classic.jar'
    sources = kit / 'api_attach_source.jar'
    exports = kit / 'export_files/api_export_files'
    for path in (api, sources, exports):
        if not path.exists():
            raise SystemExit(f'Missing Java Card SDK path: {path}')

    # api_classic.jar contains .class files, not the .exp files needed by the
    # converter. JCIDE reads additional export roots from <ExportPaths><path>.
    kit_options = config.find('JCKit_Option')
    export_paths = kit_options.find('ExportPaths')
    if export_paths is None:
        export_paths = ET.SubElement(kit_options, 'ExportPaths')
    export_paths.clear()
    ET.SubElement(export_paths, 'path').text = exports.as_posix()

    compiler = config.find('JavaCompilerOption')
    for name, value in {
        '_Source': '1.5', '_Target': '1.5', '_Encoding': 'UTF-8',
        # JCIDE lists applet entry points only. Let ECJ find package helper sources too.
        '_Adddition': f'-sourcepath "{(ROOT / "card/src").as_posix()}"',
    }.items():
        node = compiler.find(name)
        if node is None:
            node = ET.SubElement(compiler, name)
        node.text = value

    paths = config.find('Buildpaths')
    entries = paths.find('ClasspathEntry')
    entries.clear()
    # JCIDE v2 uses CPE_LIBRARY as the element name, not <item kind="CPE_LIBRARY">.
    ET.SubElement(entries, 'CPE_LIBRARY', {
        'path': api.as_posix(), 'attach_path': sources.as_posix(),
        'export_files': exports.as_posix(),
    })
    # Despite its name this property is the converter's OUTPUT directory (-d).
    # ConverterInfo selects the converter executable separately.
    paths.find('ConvertorBinDirPath').text = (ROOT / 'card/bin/Debug').as_posix()
    converter = config.find('ConverterInfo')
    converter.set('ConverterKid', 'FTSAFE')
    converter.set('ConverterName', 'ft305_for_classic')
    for index, applet in enumerate(root.findall('./USER/PKG/APPLET')):
        applet.set('index', str(index))
    ET.indent(tree)
    tree.write(project, encoding='UTF-8', xml_declaration=True)

    cp = ET.Element('classpath')
    ET.SubElement(cp, 'classpathentry', kind='output', path='.jcide/jdt/bin/Debug')
    ET.SubElement(cp, 'classpathentry', kind='src', path='src')
    ET.SubElement(cp, 'classpathentry', kind='lib', path=api.as_posix(), sourcepath=sources.as_posix())
    ET.indent(cp)
    ET.ElementTree(cp).write(ROOT / 'card/.classpath', encoding='UTF-8', xml_declaration=True)

    # JCIDE solutions keep per-build-profile project snapshots. These override
    # .jcproj on load, so updating the base project alone does not fix F7 builds.
    updated = []
    for snapshot in (ROOT / '.jcideslndata').glob('*/BuildAndDebugConfigItem/*'):
        if not snapshot.is_file():
            continue
        cached = ET.parse(snapshot)
        cached_root = cached.getroot()
        if cached_root.tag != 'JavaCardProject' or cached_root.get('name') != root.get('name'):
            continue
        previous = cached_root.find('BuildPropertyConfig')
        if previous is not None:
            cached_root.remove(previous)
        cached_root.append(deepcopy(config))
        ET.indent(cached)
        cached.write(snapshot, encoding='UTF-8', xml_declaration=True)
        updated.append(str(snapshot.relative_to(ROOT)))
    print('Configured JCIDE v2: Java Card 305u3 API + exports, ft305_for_classic, Java 1.5, UTF-8, helper source path, CAP output card/bin/Debug.')
    print(f'Updated {len(updated)} solution build profile(s): ' + ', '.join(updated))


if __name__ == '__main__':
    configure()
