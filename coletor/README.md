# Coletor

Responde no PC do dono, com a assinatura dele do Claude, as perguntas que o site põe na fila em "Só documentos". É para uso próprio: a assinatura não pode atender outras pessoas, então o código de acesso do site não deve ser compartilhado.

## Ligar pela primeira vez

```powershell
pip install -r coletor/requirements.txt
python -m coletor --novo-token
```

O segundo comando guarda o token no cofre do Windows e o copia. Cole no Railway, em `LEGAL_COLLECTOR_TOKEN`, e publique.

## Usar

```powershell
python -m coletor --verificar
python -m coletor
```

`--verificar` confere login, isolamento, token e site sem gastar limite (`--json` para programas). O segundo comando fica ligado até Ctrl+C. `--conta` escolhe a pasta de login (padrão `~/.claude-dev`) e `--modelo`, o modelo (padrão `sonnet`).

## Segurança

O Claude Code roda sem ferramentas, sem personalizações e numa pasta vazia, e recebe a pergunta pela entrada padrão. Se uma atualização tirar as opções de isolamento, o coletor não liga. A pergunta e a resposta não aparecem no registro, e em caso de falha o site recebe só um código.
