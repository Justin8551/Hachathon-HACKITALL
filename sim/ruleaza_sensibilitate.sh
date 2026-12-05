#!/bin/sh
# Sensibilitatea la praguri, sistemul propus (21 de zile, proba 14). Ruleaza cate doua odata.
# Nota: pragul de continuitate de 1,5 ore NU e un test separat. Mediana a 7 numere intregi de ore
# e tot un numar intreg, deci "cel putin 1,5" inseamna "cel putin 2". De aceea testam 1 ora.
cd "$(dirname "$0")"
# Continuitate 1 ora, toate cele 9 orase (fisierele rezultate se pun unul sub altul in
# rezultate_21_zile_proba14_tcont1.0_merge0.9.csv)
T_CONT=1.0 DAYS=21 PROBA=14 python3 final_sens.py 201 202 203 211 > log_1a.txt 2>&1 &
T_CONT=1.0 DAYS=21 PROBA=14 python3 final_sens.py 212 221 222 231 232 > log_1b.txt 2>&1
wait
# Orasul 201: continuitate 2,5 ore si contopire 85% / 95%
T_CONT=2.5 DAYS=21 PROBA=14 python3 final_sens.py 201 > log_b.txt 2>&1 &
MERGE_CO=0.85 DAYS=21 PROBA=14 python3 final_sens.py 201 > log_c.txt 2>&1
wait
MERGE_CO=0.95 DAYS=21 PROBA=14 python3 final_sens.py 201 > log_d.txt 2>&1
