import { useState } from 'react'
import './Specimen.css'

/** Answers recorded from the demo's excerpt engine for the bundled sample agreement. */
const examples = [
  { question: 'How long does the warranty last?', page: 2, answer: 'The warranty lasts 24 months from the installation date.' },
  { question: 'What is the standard setup fee?', page: 1, answer: 'The standard setup fee is $90.' },
  { question: 'Which spaceship launched?', page: null, answer: 'Nothing in this file answers that, so no page is cited.' },
] as const

const pages = {
  1: [
    ['1. Equipment', 'The agreement covers one LX-40 spectrometer and its reference standard.', 'The equipment stays at the laboratory.'],
    ['2. Installation', 'Installation includes an on-site setup visit and calibration.', 'The standard setup fee is $90.', 'Linden schedules the visit within 10 business days of delivery.'],
    ['3. Payment', 'Invoices are due within 30 days of issue.', 'Late balances carry interest of 1.5% per month.'],
  ],
  2: [
    ['4. Coverage', 'The warranty lasts 24 months from the installation date.', 'Replacement parts and labor are included.', 'Damage caused by unapproved modifications is not covered.'],
    ['5. Support', 'Support requests receive a reply within one business day.', 'The laboratory receives one calibration visit each year at no charge.'],
    ['6. Ending the agreement', 'Either party may end this agreement with 60 days of written notice.', 'Prepaid service fees are refunded for the unused period.'],
  ],
}

export default function Specimen() {
  const [selected, setSelected] = useState(0)
  const example = examples[selected]
  const page = example.page ?? 1

  return <div className="specimen">
    <div className="specimen-questions">
      <p id="specimen-label">Try it on a sample contract</p>
      <div role="group" aria-labelledby="specimen-label">
        {examples.map((item, i) => <button key={item.question} type="button" aria-pressed={i === selected} onClick={() => setSelected(i)}>{item.question}</button>)}
      </div>
      <p className="specimen-answer" aria-live="polite">
        <strong>{example.answer}</strong>
        <span>{example.page ? `linden-agreement.pdf, page ${example.page}` : 'No source'}</span>
      </p>
    </div>
    <div className="paper" aria-label={`Sample contract, page ${page}`} role="group">
      <header><b>Linden Instruments</b><span>Service agreement</span></header>
      {pages[page].map(([heading, ...lines]) => <section key={heading}>
        <h3>{heading}</h3>
        {lines.map(line => <p key={line}>{line === example.answer ? <mark key={selected}>{line}</mark> : line}</p>)}
      </section>)}
      <footer>Page {page} of 2</footer>
    </div>
  </div>
}
