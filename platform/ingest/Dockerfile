# Ingest image: Docling (parsing, layout and table models) + Tesseract OCR with German.
# Models are downloaded at build time; the parse job then runs with no network access.
FROM python:3.12.16-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-deu libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt /tmp/requirements.txt
# CPU-only PyTorch (no CUDA libraries): the extra index serves the "+cpu" wheels
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/requirements.txt

ENV DOCLING_ARTIFACTS_PATH=/opt/docling-models \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=2
RUN HF_HUB_OFFLINE=0 docling-tools models download layout tableformer -o /opt/docling-models

# Tokenizer of the embedding model (BAAI/bge-m3, pinned revision), so chunk sizes are counted in
# the tokens the embedder will see. Tokenizer files only; the model itself runs in its own container.
ARG BGE_M3_REVISION=5617a9f61b028005a4858fdac845db406aefb181
RUN HF_HUB_OFFLINE=0 hf download BAAI/bge-m3 config.json tokenizer.json tokenizer_config.json \
      special_tokens_map.json sentencepiece.bpe.model --revision ${BGE_M3_REVISION} \
      --local-dir /opt/tokenizers/bge-m3 \
 && rm -rf /opt/tokenizers/bge-m3/.cache

WORKDIR /repo/platform
