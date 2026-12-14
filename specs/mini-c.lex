# Token    mode   pattern
# For equal-length matches, the first rule wins.
WS         skip   [ \t\r\n]+

# Keywords
int        keep   int
if         keep   if
else       keep   else
while      keep   while
read       keep   read
write      keep   write

# Identifiers and integers
IDENT      keep   [a-zA-Z_][a-zA-Z0-9_]*
NUMBER     keep   [0-9]+

# Arithmetic
+          keep   \+
-          keep   -
*          keep   \*
/          keep   /

# Relational
==         keep   ==
!=         keep   !=
<=         keep   <=
>=         keep   >=
<          keep   <
>          keep   >

# Assignment and delimiters
=          keep   =
;          keep   ;
,          keep   ,
(          keep   \(
)          keep   \)
{          keep   \{
}          keep   \}
