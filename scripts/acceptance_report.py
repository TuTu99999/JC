"""Aggregate existing test evidence; this command does not rerun the tests."""
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'build/reports'


def main():
    names = ('pytest.xml', 'runner-network-regressions.xml',
             'permission-regressions.xml', 'phase7-regressions.xml')
    if (REPORTS / 'key-rotation-full.xml').exists():
        names = ('key-rotation-full.xml',)
    if (REPORTS / 'pin-policy-full.xml').exists():
        names = ('pin-policy-full.xml',)
        if (REPORTS / 'pin-policy-migration.xml').exists():
            names += ('pin-policy-migration.xml',)
    if (REPORTS / 'android-launcher-tests.xml').exists():
        names += ('android-launcher-tests.xml',)
    passed = set()
    for name in names:
        root = ET.parse(REPORTS / name).getroot()
        for case in root.iter('testcase'):
            if any(case.find(tag) is not None for tag in ('failure', 'error', 'skipped')):
                raise RuntimeError(f'Test did not pass in {name}')
            passed.add((case.get('classname'), case.get('name')))
    javascript = (REPORTS / 'javascript-final.txt').read_text(encoding='utf-8-sig')
    if not re.search(r'^# fail 0\s*$', javascript, re.M) or not re.search(r'^# skipped 0\s*$', javascript, re.M):
        raise RuntimeError('JavaScript evidence is incomplete or failed')
    count = re.search(r'^# pass (\d+)\s*$', javascript, re.M)
    if not count:
        raise RuntimeError('JavaScript result missing')
    live = json.loads((REPORTS / 'phase36-live.json').read_text())
    demo = json.loads((REPORTS / 'lab-ui-e2e.json').read_text())
    if not live['passed'] or not demo['passed']:
        raise RuntimeError('Native acceptance failed')
    summary = {
        'python_tests_passed': len(passed), 'python_test_reports': list(names),
        'javascript_tests_passed': int(count[1]), 'javascript_report': 'javascript-final.txt',
        'native_acceptance_passed': True, 'native_acceptance_report': 'phase36-live.json',
        'demo_handlers_e2e_passed': True, 'demo_handlers_report': 'lab-ui-e2e.json',
        'demo_browser_layout_checked': False,
        'demo_browser_layout_note': 'Local browser use was disabled in Work settings.',
        'oracle_restart_report': 'oracle-demo-restart.json',
        'test_warning': 'Starlette TestClient/httpx deprecation',
    }
    if (REPORTS / 'live-key-rotation.json').exists():
        rotation = json.loads((REPORTS / 'live-key-rotation.json').read_text())
        if not rotation['passed']:
            raise RuntimeError('Live automatic key rotation failed')
        summary.update(automatic_key_rotation_passed=True,
                       automatic_key_rotation_report='live-key-rotation.json')
    if 'pin-policy-full.xml' in names:
        summary.update(pin_policy_tests_passed=True,
                       pin_policy_documentation='docs/PIN_POLICY.md')
    if (REPORTS / 'android-demo-e2e.json').exists():
        android = json.loads((REPORTS / 'android-demo-e2e.json').read_text())
        if not android['passed']:
            raise RuntimeError('Android native acceptance failed')
        summary.update(android_native_e2e_passed=True,
                       android_native_e2e_report='android-demo-e2e.json',
                       android_ui_clicks_tested=android['ui_clicks_tested'])
    (REPORTS / 'phase36-summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
