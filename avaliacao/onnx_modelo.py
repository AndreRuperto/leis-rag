"""Experimento: o E5 pelo onnxruntime, sem PyTorch, com a mesma interface encode() que o app usa."""
import os

import app.search as busca


class ModeloOnnx:
    def __init__(self, arquivo):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer
        repo = "intfloat/multilingual-e5-small"
        self.tok = Tokenizer.from_file(hf_hub_download(repo, "onnx/tokenizer.json"))
        self.tok.enable_truncation(512)
        self.tok.enable_padding(pad_id=1, pad_token="<pad>")
        op = ort.SessionOptions()
        op.intra_op_num_threads = int(os.getenv("OMP_NUM_THREADS", "2"))
        op.enable_cpu_mem_arena = False
        self.sessao = ort.InferenceSession(hf_hub_download(repo, arquivo), op, providers=["CPUExecutionProvider"])
        self.entradas = {e.name for e in self.sessao.get_inputs()}

    def encode(self, textos, **_):
        import numpy as np
        lote = self.tok.encode_batch(list(textos))
        ids = np.array([x.ids for x in lote], dtype=np.int64)
        mascara = np.array([x.attention_mask for x in lote], dtype=np.int64)
        dados = {"input_ids": ids, "attention_mask": mascara, "token_type_ids": np.zeros_like(ids)}
        saida = self.sessao.run(None, {k: v for k, v in dados.items() if k in self.entradas})[0]
        media = (saida * mascara[..., None]).sum(1) / mascara.sum(1, keepdims=True)
        return media / np.linalg.norm(media, axis=1, keepdims=True)


def ligar():
    """Troca o modelo do app pelo ONNX quando ONNX_ARQUIVO está definido."""
    if arquivo := os.getenv("ONNX_ARQUIVO"):
        busca.encoder = lambda: ModeloOnnx(arquivo)
