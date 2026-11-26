"""Open the local card UI using the existing development approver account."""
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
import webbrowser

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from releasepass.dev import main as start_services
    start_services()
    with httpx.Client(timeout=15, trust_env=False) as client:
        page = client.get('http://127.0.0.1:8000/demo/')
        if page.status_code != 200:
            raise RuntimeError('Restart the backend to load the new /demo/ UI, then run this command again.')
        credentials = json.loads((ROOT / 'data/demo-credentials.json').read_text())
        result = client.post('http://127.0.0.1:8000/auth/login', json={
            'username': 'approver', 'password': credentials['accounts']['approver']['password'],
        })
        if result.status_code != 200:
            raise RuntimeError('The local approver account could not log in. Open /demo/ to log in manually.')
        token = result.json()['access_token']
        headers = {'Authorization': 'Bearer ' + token}
        try:
            pairing = (ROOT / 'data/bridge-token.txt').read_text().strip()
            launch = {'token': token, 'pairing': pairing}
            pin_path = ROOT / 'data/demo-card.json'
            if pin_path.exists():
                demo_card = json.loads(pin_path.read_text())
                cards = client.get('http://127.0.0.1:8000/cards', headers=headers)
                cards.raise_for_status()
                if any(card['id'] == demo_card['card_id'] and card['status'] == 'ACTIVE'
                       for card in cards.json()):
                    from scripts.open_lab import current_card_metadata
                    try:
                        card_id,salt=current_card_metadata(demo_card['reader'])
                        if card_id==demo_card['card_id'] and salt==demo_card.get('salt_hex'):
                            launch['pin'] = demo_card['pin']
                    except Exception:
                        pass
            # Fragments stay client-side. The UI removes this fragment immediately
            # and keeps the optional demo PIN only in memory, never browser storage.
            url = 'http://127.0.0.1:8000/demo/#' + urlencode(launch)
            if not webbrowser.open(url, new=2):
                raise RuntimeError('The browser could not open the demo. Open http://127.0.0.1:8000/demo/ manually.')
        except BaseException:
            client.post('http://127.0.0.1:8000/auth/logout', headers=headers)
            raise
    print('Requested browser open at http://127.0.0.1:8000/demo/ using the local approver account.')


if __name__ == '__main__':
    main()
