import subprocess
import sys

from openpyxl import load_workbook

subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", "out/recalc",
                "out/Maruti_Sarvam_Wave1_ROI_model.xlsx"], capture_output=True, check=True)
wb = load_workbook("out/recalc/Maruti_Sarvam_Wave1_ROI_model.xlsx", data_only=True)
errs = [(s.title, c.coordinate, c.value) for s in wb.worksheets for row in s.iter_rows()
        for c in row if isinstance(c.value, str) and (c.value.startswith("#") or "Err:" in c.value)]
print("errors:", errs[:10])
ws = wb["Summary"]
for row in ws.iter_rows(min_row=5, values_only=True):
    if row[0]:
        print(f"{row[0][:28]:28} {str(row[1] or ''):12}",
              " ".join(f"{v:8.1f}" if isinstance(v, (int, float)) else f"{str(v):>8}" for v in row[2:]))
if "-v" in sys.argv:
    for name in ["UC1 Lead call-back", "UC2 Test drive booking", "UC3 Service booking"]:
        print("==", name)
        for row in wb[name].iter_rows(min_row=5, values_only=True):
            if row[0]:
                print(f"  {row[0][:50]:50}", " ".join(f"{v:12,.1f}" if isinstance(v, (int, float)) else "" for v in row[4:7]))
