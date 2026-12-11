import React, { useState } from 'react';
import { ChevronDown, ChevronUp, Copy, Check, FlaskConical, Play } from 'lucide-react';

const SAMPLE_SCRIPTS = [
  {
    id: 'tenglish-routine',
    title: 'Tenglish Routine Call',
    urgencyLabel: 'ROUTINE // LOW',
    urgencyClass: 'bg-emerald-subtle text-emerald-booked border border-emerald-200',
    languageLabel: 'TELUGU-ENGLISH',
    phrase:
      'Naku mild cold and routine checkup kavali Dr. James Chen tho tomorrow 11:00 AM ki, na phone 9876543210',
  },
  {
    id: 'high-urgency-symptom',
    title: 'High-Urgency Symptom Call',
    urgencyLabel: 'PRIORITY // HIGH',
    urgencyClass: 'bg-red-50 text-red-700 border border-red-300 animate-pulse',
    languageLabel: 'HINDI-ENGLISH',
    phrase:
      'Mujhe subah se chest pain aur dizziness ho raha hai, Dr. Sarah Lin today 11:00 AM chahiye, phone 9123456789',
  },
];

export default function QuickTestScriptsBar({ isOpen, onToggle, onSendSample }) {
  const [copiedId, setCopiedId] = useState(null);

  const handleCopy = async (id, phrase) => {
    try {
      await navigator.clipboard.writeText(phrase);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1800);
    } catch (err) {
      console.warn('Clipboard copy failed:', err);
    }
  };

  return (
    <div className="bg-white border border-hairline rounded-lg shadow-tactile overflow-hidden">
      <button
        type="button"
        onClick={onToggle}
        className="w-full px-3.5 py-2.5 flex items-center justify-between gap-3 text-left hover:bg-[#FBFBFA] transition-colors"
      >
        <div className="flex items-center gap-2 font-mono text-xs">
          <FlaskConical className="w-4 h-4 text-burnt-orange shrink-0" />
          <span className="font-bold uppercase tracking-wider text-carbon-ink">
            Quick Test Scripts (For Reviewers)
          </span>
          <span className="hidden sm:inline-block px-1.5 py-0.5 rounded text-[9px] bg-[#EEEEEC] text-slate-label border border-hairline uppercase">
            2 TRIAGE SAMPLES
          </span>
        </div>

        <div className="flex items-center gap-2 font-mono text-[10px] text-slate-label uppercase tracking-wider">
          <span className="hidden md:inline">
            {isOpen ? 'Hide sample phrases' : 'Expand Tenglish & High-Urgency samples'}
          </span>
          {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </div>
      </button>

      {isOpen && (
        <div className="border-t border-hairline bg-[#F7F7F5] p-3.5 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {SAMPLE_SCRIPTS.map((sample) => {
              const isCopied = copiedId === sample.id;
              return (
                <div
                  key={sample.id}
                  className="bg-white border border-hairline rounded-md p-3 shadow-tactile flex flex-col justify-between gap-2.5"
                >
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-1.5 mb-2">
                      <span className="font-mono text-[11px] font-bold text-carbon-ink uppercase tracking-wide">
                        {sample.title}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <span className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold uppercase ${sample.urgencyClass}`}>
                          {sample.urgencyLabel}
                        </span>
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold uppercase bg-[#EEEEEC] text-slate-label border border-hairline">
                          {sample.languageLabel}
                        </span>
                      </div>
                    </div>
                    <p className="font-mono text-[11px] text-carbon-ink bg-[#F7F7F5] border border-hairline rounded p-2 select-all leading-relaxed">
                      {sample.phrase}
                    </p>
                  </div>

                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => handleCopy(sample.id, sample.phrase)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-white hover:bg-[#F7F7F5] border border-hairline text-carbon-ink font-mono text-[10px] font-semibold uppercase tracking-wider shadow-tactile transition-colors"
                    >
                      {isCopied ? (
                        <>
                          <Check className="w-3 h-3 text-emerald-booked" />
                          <span className="text-emerald-booked">COPIED</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3 text-slate-label" />
                          <span>COPY PHRASE</span>
                        </>
                      )}
                    </button>

                    {onSendSample && (
                      <button
                        type="button"
                        onClick={() => onSendSample(sample.phrase)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-burnt-orange hover:bg-[#E04500] text-white font-mono text-[10px] font-bold uppercase tracking-wider shadow-tactile transition-colors"
                        title="Open TRY CALL drawer and test this phrase immediately"
                      >
                        <Play className="w-3 h-3" />
                        <span>TEST IN CALL</span>
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
          <p className="font-mono text-[10px] text-slate-label">
            TIP: Click <span className="font-bold text-carbon-ink">COPY PHRASE</span> or{' '}
            <span className="font-bold text-carbon-ink">TEST IN CALL</span>, then reply{' '}
            <span className="font-bold text-carbon-ink">&quot;Yes&quot;</span> (or{' '}
            <span className="font-bold text-carbon-ink">&quot;Avunu&quot;</span> /{' '}
            <span className="font-bold text-carbon-ink">&quot;Haan&quot;</span>) after the mandatory phone digit read-back to confirm booking.
          </p>
        </div>
      )}
    </div>
  );
}
