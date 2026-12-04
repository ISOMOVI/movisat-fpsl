"""O formato que o Harmonit DEVOLVE para um cliente, e os tipos auxiliares.

🚨 LER O QUE ELES MANDAM ANTES DE MONTAR O QUE SE MANDA. Payload montado so
pelo esquema ja deu errado neste projeto: o esquema diz "string" e o campo real
vem `"021"`, com o zero de discagem colado.

⚠️ `/ObterClientePorCpfCnpj` TEM A ARMADILHA DO `list` x `dict`: existe devolve
`list`, nao existe devolve `dict` com `data: []` -- e esse dict e TRUTHY.
"""
import asyncio
import json
import sys

s = json.load(open("swagger.json", encoding="utf-8"))
for n, d in s["definitions"].items():
    curto = n.split(".")[-1]
    if curto.endswith("PhoneContatoDTO") or curto.endswith("EnumTipoPessoa"):
        print(f"[{curto}] type={d.get('type')} enum={d.get('enum')}")
        for k, v in (d.get("properties") or {}).items():
            print(f"    {k:20} {v.get('type')}")

for rota in ("/ObterCliente", "/ObterClientePorCpfCnpj"):
    ps = s["paths"][rota]["get"].get("parameters") or []
    print(f"\n{rota} parametros: {[(p.get('name'), p.get('in'), p.get('type')) for p in ps]}")

DOC = sys.argv[1] if len(sys.argv) > 1 else "08897417000291"


async def main():
    from fpsl_weso import harmonit_client as hc
    await hc.start_harmonit_client()
    try:
        r = await hc.harmonit_get("/ObterClientePorCpfCnpj", {"cpfCnpj": DOC})
        print("\n--- /ObterClientePorCpfCnpj cru ---")
        print("tipo:", type(r).__name__)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:2800])
    finally:
        await hc.stop_harmonit_client()


asyncio.run(main())
