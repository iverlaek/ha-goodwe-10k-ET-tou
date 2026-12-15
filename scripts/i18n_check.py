#!/usr/bin/env python3
"""Check GoodWe TOU i18n catalog completeness (en/nl/de required)."""
import json, re, sys, pathlib
root = pathlib.Path(__file__).resolve().parents[1]
src = (root/'custom_components/goodwe_tou/www/goodwe-tou-i18n.js').read_text()
m = re.search(r'window\.GOODWE_TOU_I18N\s*=\s*(\{.*\})\s*;\s*window\.goodweTouLang', src, re.S)
if not m:
    print('ERROR: could not parse i18n catalog'); sys.exit(2)
cat = json.loads(m.group(1))
required = ['en','nl','de']
base = cat.get('en', {})
missing = []
for lang in required:
    if lang not in cat:
        missing.append((lang,'<missing language>'))
        continue
    for k in base.keys():
        if k not in cat[lang] or cat[lang][k] in (None,''):
            missing.append((lang,k))
if missing:
    print(f'Missing translations: {len(missing)}')
    for lang,k in missing[:50]: print(f' - {lang}: {k}')
    sys.exit(1)
print(f'OK: {len(base)} keys x {len(required)} languages')
