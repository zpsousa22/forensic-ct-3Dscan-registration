import os

# Função stub que simula o algoritmo de alinhamento entre TAC e scan 3D
# Por agora só escreve um ficheiro de texto com os dados de entrada; no futuro,
# esta função é substituída pelo algoritmo real (extração de superfície, ICP, etc.)
def run_alignment(ct_path, scan_path, destination_path):
    try:
        with open(destination_path, "w") as output_file:
            output_file.write(f"CT: {ct_path}\n")
            output_file.write(f"Scan: {scan_path}\n")
        return True, None
    except OSError as exc:
        return False, f"Erro ao gerar o ficheiro de registration: {exc}"