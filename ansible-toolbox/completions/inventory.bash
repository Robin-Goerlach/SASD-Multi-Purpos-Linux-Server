# Optional static completion. No external commands or inventory reads.
_sasd_inventory() {
    local cur
    cur="$2"
    COMPREPLY=( $(compgen -W 'init list show search add edit remove disable enable group profile backup restore import export compare permissions summary validate path capabilities doctor --global --home --local --inventory --profile --ansible --provider --format --all --apply --recover --replace --file --against --type --address --user --port --path --help --version -g -H -l -i -h -V' -- "$cur") )
}
complete -F _sasd_inventory inventory sasd-inventory
