# Imagens da medição de memória. O código entra por volume; aqui ficam só as dependências.
FROM python:3.12-slim
WORKDIR /srv
COPY app/requirements*.txt /srv/app/
ARG VARIANTE=base
RUN pip install --no-cache-dir -r app/requirements.txt \
    && if [ "$VARIANTE" = torch ]; then pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
         && pip install --no-cache-dir -r app/requirements-embeddings.txt; fi \
    && if [ "$VARIANTE" = onnx ]; then pip install --no-cache-dir onnxruntime "tokenizers>=0.23,<1" huggingface_hub numpy; fi
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
