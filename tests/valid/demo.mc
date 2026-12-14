int n;
int sum = 0;
int i = 1;
read(n);
while (i <= n) {
    if (i == 3) {
        sum = sum + i * 2;
    } else {
        sum = sum + i;
    }
    i = i + 1;
}
write(sum);
