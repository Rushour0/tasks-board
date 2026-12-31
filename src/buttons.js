// A reply may end in a line [[buttons: A | B | C]]. The line comes off the text and the choices become buttons under the message. A tap sends
// the words as the person's, marked "tapped": it is never a typed yes. So nothing that looks like one, or like a link or markup, is offered.
const LINE = /(?:^|\n)[ \t]*`*\[\[[ \t]*buttons[ \t]*:([^\n]*?)\]\]`*\s*$/i;
const BAD = /[<>[\]{}`*]|__|~~|^\s*#|\p{Cf}|:\/\/|www\.|\b[a-z0-9-]+\.(?:com|org|net|io|dev|app|ai|co|in|uk|de|me|info|sh|xyz)\b|^\W*yes\W*:/iu;

export function buttons(text) {
  const m = LINE.exec(text);
  if (!m) return { text, labels: null };
  const labels = m[1].split("|").map((l) => l.trim());
  const fine = labels.length >= 2 && labels.length <= 4 && labels.every((l) => l && [...l].length <= 40 && !BAD.test(l.normalize("NFKC")));
  return { text: text.slice(0, m.index).trimEnd(), labels: fine ? labels : null };
}
