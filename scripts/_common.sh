# Shared by the control scripts. Finds the Function app in rg-watchtower.
RG=${RG:-rg-watchtower}
APP=${APP:-$(az functionapp list -g "$RG" --query "[0].name" -o tsv)}
[[ -n "$APP" ]] || { echo "No Function app found in $RG" >&2; exit 1; }
