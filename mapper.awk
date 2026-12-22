BEGIN { FS="," }
# Group each matched reading by segment and hour. First tab divides key from value.
{ printf "%s:%02d\t1,%d,%d\n", $1, $2, $3, ($3*2 < $4) }
