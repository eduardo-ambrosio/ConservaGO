import csv,json,re,sys
from pathlib import Path

def main(origem, destino):
    texto = (origem / "mapa_contornos_2026.html").read_text(encoding="utf-8")
    grupos = {}
    chaves = {
        "Vegetação observada em 2025": "observada",
        "Contorno estimado após validação": "contorno",
        "Ganho estimado após validação": "ganho",
        "Perda estimada após validação": "perda",
        "Cenário exploratório sem validação suficiente": "cenario",
    }
    for rotulo, grupo in re.findall(r'("(?:[^"\\]|\\.)*")\s*:\s*(feature_group_\w+),', texto):
        if json.loads(rotulo) in chaves:
            grupos[grupo] = chaves[json.loads(rotulo)]
    if set(grupos.values()) != set(chaves.values()):
        raise ValueError("Camadas da exportação não reconhecidas.")
    camadas = dict(re.findall(r'(geo_json_\w+)\.addTo\((feature_group_\w+)\)', texto))
    with (origem / "previsao_por_uc.csv").open(encoding="utf-8-sig", newline="") as arquivo:
        unidades = {r["id"]: {"situacao": r["situacao"], "camadas": {}} for r in csv.DictReader(arquivo)}
    for m in re.finditer(r'(geo_json_\w+)_add\((\{"features":[^\n]*?)\);', texto):
        tipo = grupos.get(camadas.get(m[1]))
        if not tipo:
            continue
        colecao = json.loads(m[2])
        ids = {f["properties"]["id"] for f in colecao["features"]}
        if len(ids) != 1:
            raise ValueError("Cada camada deve pertencer a uma UC.")
        id_uc = ids.pop()
        dados = unidades[id_uc]["camadas"]
        for f in colecao["features"]:
            f["properties"] = {}
        dados[tipo] = colecao
    destino.mkdir(parents=True, exist_ok=True)
    indice = {}
    for id_uc, resultado in unidades.items():
        dados = resultado["camadas"]
        indice[id_uc] = {"situacao": resultado["situacao"], "camadas": list(dados)}
        if dados:
            if "observada" not in dados or not ({"contorno", "cenario"} & dados.keys()):
                raise ValueError(f"Exportação incompleta: {id_uc}")
            (destino / f"{id_uc.replace(':','_')}.json").write_text(
                json.dumps(dados, separators=(",", ":")), encoding="utf-8"
            )
    (destino / "indice.json").write_text(json.dumps(indice, ensure_ascii=False), encoding="utf-8")
    print(f"Unidades: {len(indice)}; com camadas: {sum(bool(r['camadas']) for r in indice.values())}")

if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

