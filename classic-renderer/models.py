# models.py (Claude 2026-12-27): the robot models and their download (pinned versions, resume, sha256). Used by launcher.pyw and setup/install.py. Standard library only.
import hashlib, os, urllib.request

HF = 'https://huggingface.co/vrfai/%s/resolve/%s/%s'
# Models tab: name, subfolder of the models folder ('' = the folder itself), vrfai repo, pinned revision,
# files (path in the repo or a full URL, size in bytes, sha256 from Hugging Face; '' = small file, size check only)
# GR00T N1.7 text tokenizer: nvidia/Cosmos-Reason2-2B is gated (login); Simoji's copy has the same files (same git blob ids).
TOK17 = 'https://huggingface.co/Simoji/Cosmos-Reason2-2B/resolve/e11b59e1dea3767d747b693e70d2db8931ef398c/'
DOWNLOADS = [
    ('SmolVLA', '', 'smolvla-libero-gguf', '349851cd4e872d199c75e1802f037c8026767190',
     [('smolvla-libero.gguf', 1126360736, '6fb2d475c98b4c2cef3e27c4eff4e67b483740cbf983fff320a3b8a5e5f74fe8')]),
    ('TurboVLA', '', 'turbovla-libero-gguf', '3486fe301e08d41f296a298d1553505bba54df90',
     [('turbovla-libero-f32.gguf', 861940224, '6f44aa37f65d9210e46732ebd987ebe19ffb6a87a8b1168f5e603d88dd8c6131')]),
    ('pi0.5', '', 'pi05-libero-gguf', 'b8e458bc549a81cd0e9f63d0e91033e5d9cc5d82',
     [('pi05-libero.gguf', 12586925728, 'f9b585b12cbe56bc6b531d40cc45dd1f9036478d5b9f200c1b32aaf323ef6471')]),
    ('GR00T N1.6 (community LIBERO model)', 'gr00tn1d6-libero', 'gr00tn1d6-libero-gguf', '6f0696c910e2ad9382c8bb151ef8de084acb8b0c',
     [('gr00tn1d6-libero.gguf', 9161741408, 'f93052789fb4dbc99ba77222ed7ec60b628ed7802c91e1d2a5a4a2634cb71f3e'),
      ('added_tokens.json', 941, ''), ('chat_template.json', 1023, ''), ('dataset_statistics.json', 5262, ''), ('merges.txt', 1671852, ''),
      ('special_tokens_map.json', 781, ''), ('tokenizer_config.json', 12035, ''), ('vocab.json', 3383407, '')]),
    ('GR00T N1.7 LIBERO-10 (NVIDIA; Long scene set only)', 'gr00tn1d7-libero-10', 'gr00tn1d7-libero-gguf', '5fd0b510b98b67a9328c4134d7ba0bbd256cbcfb',
     [('libero_10/gr00tn1d7-libero-10.gguf', 6292421760, 'cfcee4f65a22f952999946d0262cd1020facd458f2b1ffce06ff6c1c39058a84'),
      ('libero_10/dataset_statistics.json', 5319, '')] +
     [(TOK17 + n, size, '') for n, size in (('tokenizer.json', 7032403), ('tokenizer_config.json', 10868), ('chat_template.json', 5502),
                                            ('vocab.json', 2776833), ('merges.txt', 1671839), ('config.json', 1505), ('preprocessor_config.json', 390))]),
    ('ACT for gym-aloha (transfer cube)', '', '', '',
     [('https://huggingface.co/ravediamond/act-aloha-sim-transfer-cube-gguf/resolve/f319a4f3c1ea908502f52692624e6db3e663888c/act-aloha-sim-transfer-cube-f32.gguf', 136892672, '96c8f432f3db2d0cdfbcd74e9db09bc7b80632be49cce2503b4e79ba287c56a7')]),
    ('SmolVLA for Meta-World', '', '', '',
     [('https://github.com/koza-coder/robot-sim/releases/download/v0.8.0/smolvla-metaworld.gguf', 815049888, 'd6c973f1ef60feabee7bdccc19847f6c794b007ef0a7880c96f4242d5c022019')]),
    ('Evo-1', '', 'evo1-libero-gguf', 'c76eb353aa02c82eb6fc298180aae43b064a5918',
     [('evo1-libero.gguf', 1552316480, 'ef61ec7c4041826b16ffceac222934877ebeaae1002fd5b72c3afa8b301dafd3')]),
    ('Octo-small', '', 'octo-small-libero-gguf', 'a8739ff83b1f399d324cd6fe36b4327e58bbbfd4',
     [('octo-small-libero-f32.gguf', 547499200, '9b4e719b801119839beb5f81192c2f39844c78e0337ff8e686e64d9a90b0fab5')]),
]
KEYS = ['smolvla', 'turbovla', 'pi05', 'gr00t-n16', 'gr00t-n17', 'act-aloha', 'smolvla-metaworld', 'evo1', 'octo']  # short names, same order as DOWNLOADS


def paths(d, mdir):
    """[(address, file, size, sha256)] of one DOWNLOADS entry"""
    _, sub, repo, rev, files = d
    return [(p if p.startswith('https://') else HF % (repo, rev, p), os.path.join(mdir, sub, os.path.basename(p)), size, sha) for p, size, sha in files]


def state(d, mdir):
    files = paths(d, mdir)
    if all(os.path.isfile(f) and os.path.getsize(f) == size for _, f, size, _ in files):
        return 'ready'
    if any(os.path.isfile(f) or os.path.isfile(f + '.part') for _, f, _, _ in files):
        return 'partly downloaded'
    return 'not downloaded'


def fetch(d, mdir, progress, stopped):
    """Downloads one entry; progress(fraction, text), stopped() -> True ends it. Returns '' or what went wrong."""
    files = paths(d, mdir)
    total, base = sum(f[2] for f in files), 0
    for url, out, size, sha in files:
        bad = ''
        if not (os.path.isfile(out) and os.path.getsize(out) == size):
            os.makedirs(os.path.dirname(out), exist_ok=True)
            for _ in range(5):  # a dropped connection resumes from the .part file
                bad = get(url, out, size, lambda n: progress((base + n) / total, '%s: %.2f of %.2f GB' % (d[0], (base + n) / 1e9, total / 1e9)), stopped)
                if not bad or stopped():
                    break
        if not bad and sha:
            progress((base + size) / total, '%s: checking sha256 of %s' % (d[0], os.path.basename(out)))
            if sha256(out, stopped) != sha:
                bad = 'sha256 of %s does not match (file kept)' % os.path.basename(out)
        if stopped():
            return 'stopped'
        if bad:
            return bad
        base += size
    return ''


def get(url, out, size, progress, stopped):
    part = out + '.part'
    have = os.path.getsize(part) if os.path.isfile(part) else 0
    if have > size:
        os.remove(part)
        have = 0
    if have < size:
        req = urllib.request.Request(url, headers={'User-Agent': 'robot-sim', 'Range': 'bytes=%d-' % have})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status != 206:
                    have = 0  # the server sent the whole file
                with open(part, 'ab' if have else 'wb') as f:
                    n, last = have, 0
                    while not stopped():
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        n += len(chunk)
                        if n - last >= 4 << 20:
                            progress(n)
                            last = n
        except OSError as e:  # URLError, HTTPError and timeouts are OSErrors
            return str(e)
        if stopped():
            return 'stopped'
    if os.path.getsize(part) != size:
        return '%s has %d bytes, expected %d' % (os.path.basename(out), os.path.getsize(part), size)
    os.replace(part, out)
    return ''


def sha256(path, stopped):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(8 << 20), b''):
            if stopped():
                return 'stopped'
            h.update(chunk)
    return h.hexdigest()
