"""Sample JavaScript snippets shown in the UI."""

EXAMPLES: dict[str, str] = {
    "Fibonacci (memoized)": """\
const memo = new Map();
function fib(n) {
  if (n <= 1) return n;
  if (memo.has(n)) return memo.get(n);
  const v = fib(n - 1) + fib(n - 2);
  memo.set(n, v);
  return v;
}
for (let i = 0; i <= 10; i++) {
  console.log(`fib(${i}) = ${fib(i)}`);
}
""",
    "Array methods": """\
const nums = [5, 3, 8, 1, 9, 2];
const evens = nums.filter(n => n % 2 === 0);
const squares = nums.map(n => n * n);
const total = nums.reduce((acc, n) => acc + n, 0);
const sorted = [...nums].sort((a, b) => a - b);
console.log("evens:", evens.join(", "));
console.log("squares:", squares.join(", "));
console.log("total:", total);
console.log("sorted:", sorted.join(" < "));
""",
    "Class + inheritance": """\
class Shape {
  constructor(name) { this.name = name; }
  area() { return 0; }
  describe() { return `${this.name} with area ${this.area().toFixed(2)}`; }
}
class Circle extends Shape {
  constructor(r) { super("Circle"); this.r = r; }
  area() { return Math.PI * this.r * this.r; }
}
class Rect extends Shape {
  constructor(w, h) { super("Rect"); this.w = w; this.h = h; }
  area() { return this.w * this.h; }
}
const shapes = [new Circle(1.5), new Rect(2, 3.5)];
shapes.forEach(s => console.log(s.describe()));
""",
    "Word frequency": """\
const text = "the quick brown fox jumps over the lazy dog the fox";
const counts = {};
for (const word of text.split(" ")) {
  counts[word] = (counts[word] || 0) + 1;
}
const top = Object.entries(counts)
  .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
  .slice(0, 3);
for (const [word, n] of top) console.log(`${word}: ${n}`);
""",
}
