"""E5 pelo ONNX Runtime, sem PyTorch: cabe num servidor pequeno. Medições em docs/measurements/README.md."""
import os
from pathlib import Path

REPO = "intfloat/multilingual-e5-small"
# Revisão fixa: vetores do banco e das perguntas saem sempre do mesmo arquivo, e o cache dispensa a rede.
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
DEFAULT_FILE = "onnx/model_qint8_avx512_vnni.onnx"
MAX_TOKENS = 512
# Fixo porque, em contêiner, o ONNX Runtime conta os núcleos da máquina inteira.
THREADS = 2


def model_files():
    """Baixa (ou acha no cache) o tokenizador e o modelo. EMBEDDING_ONNX_FILE troca o arquivo do modelo."""
    from huggingface_hub import hf_hub_download
    model = os.getenv("EMBEDDING_ONNX_FILE") or DEFAULT_FILE
    return tuple(hf_hub_download(REPO, name, revision=REVISION) for name in ("sentencepiece.bpe.model", model))


def token_ids(pieces):
    """Converte os ids do sentencepiece para os do XLM-R: <s>=0, </s>=2, desconhecido=3 e o resto deslocado em 1."""
    return [0, *(piece + 1 if piece else 3 for piece in pieces[:MAX_TOKENS - 2]), 2]


class OnnxE5:
    """Mesma interface encode() do sentence-transformers, só com o que o app usa."""

    def __init__(self):
        import onnxruntime as ort
        import sentencepiece
        tokenizer, model = model_files()
        # sentencepiece no lugar de tokenizers: mesmos ids, com cerca de 240 MB a menos.
        # Em bytes, porque no Windows ele não abre caminho com acento.
        self.tokenizer = sentencepiece.SentencePieceProcessor(model_proto=Path(tokenizer).read_bytes())
        options = ort.SessionOptions()
        options.intra_op_num_threads = THREADS
        options.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts, **_):
        import numpy as np
        vectors = []
        # Um por vez: no int8 a escala depende do lote, e assim o vetor de um texto não muda com os vizinhos.
        for text in texts:
            ids = np.array([token_ids(self.tokenizer.encode(text))], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": np.zeros_like(ids)}
            output = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]
            mean = output[0].mean(axis=0)
            vectors.append(mean / np.linalg.norm(mean))
        return np.array(vectors)


if __name__ == "__main__":   # usado no Dockerfile: o modelo entra na imagem
    print(*model_files(), sep="\n")
