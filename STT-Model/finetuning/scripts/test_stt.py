import torch
from transformers import pipeline

asr = pipeline(
    "automatic-speech-recognition",
    model="IFM/Jais-ASR",
    trust_remote_code=True,
    device_map="auto",
    dtype=torch.bfloat16,
    max_memory={
        0: "6GiB",
        "cpu": "24GiB",
    }
)
result = asr("speech.wav", max_new_tokens=256)
print(result["text"])

