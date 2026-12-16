/* Genera docs/scheda-tecnica-siglobal-unipi.docx dalla versione Markdown (stesso contenuto).
   Uso: NODE_PATH=$(npm root -g) node scripts/scheda_docx.js */
const fs = require("fs");
const path = require("path");
const { Document, Packer, Paragraph, Table, TableRow, TableCell, TextRun, HeadingLevel, WidthType } = require("docx");

const md = fs.readFileSync(path.join(__dirname, "../docs/scheda-tecnica-siglobal-unipi.md"), "utf8").split("\n");
const runs = (text, bold = false) => {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/).filter(Boolean);
  return parts.map(p => p.startsWith("`") ? new TextRun({ text: p.slice(1, -1), font: "Consolas", bold })
    : p.startsWith("**") ? new TextRun({ text: p.slice(2, -2), bold: true }) : new TextRun({ text: p, bold }));
};
const children = [];
let table = null;
const flush = () => {
  if (!table) return;
  const [head, ...rows] = table;
  children.push(new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    rows: [head, ...rows].map((cells, i) => new TableRow({
      tableHeader: i === 0,
      children: cells.map(c => new TableCell({ children: [new Paragraph({ children: runs(c.replace(/________/g, "                    "), i === 0) })] })),
    })),
  }));
  children.push(new Paragraph(""));
  table = null;
};
for (const line of md) {
  if (line.startsWith("|")) {
    if (/^\|[-:| ]+\|$/.test(line)) continue;
    const cells = line.slice(1, -1).split("|").map(s => s.trim());
    (table = table || []).push(cells);
    continue;
  }
  flush();
  if (line.startsWith("# ")) children.push(new Paragraph({ text: line.slice(2), heading: HeadingLevel.TITLE }));
  else if (line.startsWith("## ")) children.push(new Paragraph({ text: line.slice(3), heading: HeadingLevel.HEADING_1 }));
  else if (line.trim()) children.push(new Paragraph({ children: runs(line) }));
}
flush();
const doc = new Document({ creator: "Residence Le Benedettine", title: "Scheda tecnica", sections: [{ children }] });
Packer.toBuffer(doc).then(buf => fs.writeFileSync(path.join(__dirname, "../docs/scheda-tecnica-siglobal-unipi.docx"), buf));
