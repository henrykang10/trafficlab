BEGIN { FS="\t" }
function emit() {
 if (key!="") {split(key,a,":");printf "%s,%d,%d,%d,%d\n",a[1],a[2],n,total,slow}
}
$1!=key {emit(); key=$1; n=total=slow=0}
{split($2,b,","); n+=b[1]; total+=b[2]; slow+=b[3]}
END {emit()}
