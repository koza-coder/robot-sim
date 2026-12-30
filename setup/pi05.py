"""Prepare the local pi0.5 tokenizer and state quantiles on first use."""
import hashlib
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen


def download(path, url, sha256):
    with urlopen(url, timeout=90) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f'Unexpected SHA-256 for {url}')
    path.write_bytes(data)


def prepare(folder):
    from transformers import GemmaTokenizerFast

    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        vocab = stage / 'tokenizer.model'
        download(vocab, 'https://storage.googleapis.com/big_vision/paligemma_tokenizer.model',
                 '8986bb4f423f07f8c7f70d0dbe3526fb2316056c17bae71b1ea975e77a168fc6')
        download(stage / 'stats.json', 'https://huggingface.co/datasets/lerobot/libero/resolve/main/meta/stats.json',
                 'd4e03a22ef5d89a910e32c233a509465ad0d265381a06745917d69fd8924a635')
        tokenizer = GemmaTokenizerFast(vocab_file=str(vocab), bos_token='<bos>', eos_token='<eos>',
                                       unk_token='<unk>', pad_token='<pad>', add_bos_token=True, add_eos_token=False)
        tokenizer.save_pretrained(stage)
        for name in ('special_tokens_map.json', 'tokenizer_config.json', 'stats.json', 'tokenizer.json'):
            (stage / name).replace(folder / name)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]))
