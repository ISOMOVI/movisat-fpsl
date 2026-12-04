"""O esquema real de `POST /Cliente/CadastrarOuAtualizar`, lido do swagger.

🚨 A E1 EXIGE PAYLOAD COMPLETO. Montar o corpo de cabeca e o caminho do 27/07
(88 veiculos criados por um `PUT` sem `veiculoId`): o que falta no corpo o ERP
trata como vazio, nao como "nao mexa".

⚠️ O arquivo e SWAGGER 2.0, nao OpenAPI 3: o corpo vem em `parameters[in=body]`
e os tipos em `definitions`, nao em `components.schemas`.
"""
import json
import sys

REF = "$ref"
s = json.load(open("swagger.json", encoding="utf-8"))
op = s["paths"]["/Cliente/CadastrarOuAtualizar"]["post"]
corpo = [p for p in op["parameters"] if p.get("in") == "body"][0]
raiz = corpo["schema"][REF].split("/")[-1]


def mostrar(nome, nivel=0, vistos=None):
    vistos = vistos if vistos is not None else set()
    curto = nome.split(".")[-1]
    if nome in vistos:
        print("  " * nivel + f"[{curto}] (ja mostrado)")
        return
    vistos.add(nome)
    d = s["definitions"].get(nome)
    if not d:
        print("  " * nivel + f"[{curto}] NAO ESTA EM definitions")
        return
    print("  " * nivel + f"[{curto}] required={d.get('required')}")
    for k, v in (d.get("properties") or {}).items():
        sub = v.get(REF) or (v.get("items") or {}).get(REF) or ""
        tipo = v.get("type", "objeto")
        print("  " * (nivel + 1) + f"{k:30} {tipo:10} {sub.split('.')[-1]}")
        if sub and nivel < 2:
            mostrar(sub.split("/")[-1], nivel + 2, vistos)


mostrar(raiz)
sys.exit(0)
