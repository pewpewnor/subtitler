# Subtitler

## Setting Up OpenAI Whisper Locally (For Offline Use)

python3 -m pip install openai-whisper

- Download OpenAI Whisper model, encoder.json, and vobac.bpe
- Put the fiels <Model Name>.pt, encoder.json, and vocab.bpe in the same folder
- Edit the file e.g. `~/.local/lib/python3.10/site-packages/tiktoken_ext/openai_public.py` (if you are on Linux / MacOS) or `C:\Users\<Your Username>\AppData\Local\Programs\Python\Python310-32\Lib\site-packagespython3.9/site-packages/tiktoken_ext/openai_public.py` (if you are on Windows) to change the gpt2 function to the following:

```py
def gpt2():
    mergeable_ranks = data_gym_to_mergeable_bpe_ranks(
        vocab_bpe_file="[Folder Path]/vocab.bpe",
        encoder_json_file="[Folder Path]/encoder.json",
    )
```
