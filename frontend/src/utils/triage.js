/**
 * Shared urgency badge styling and language tag formatting for the Doctor Triage Dashboard.
 */

export function normalizeUrgency(urgencyLevel) {
  const val = String(urgencyLevel || 'LOW').trim().toUpperCase();
  if (val === 'HIGH') return 'HIGH';
  if (val === 'MODERATE') return 'MODERATE';
  return 'LOW';
}

export function getUrgencyMeta(urgencyLevel) {
  const level = normalizeUrgency(urgencyLevel);
  if (level === 'HIGH') {
    return {
      level: 'HIGH',
      label: 'PRIORITY // HIGH',
      badgeClass:
        'bg-red-50 text-red-700 border border-red-300 shadow-sm animate-pulse',
      dotClass: 'bg-red-600',
      stripClass: 'bg-red-600',
      receiptBorderClass: 'border-red-500/40',
      rowAccentClass: 'bg-red-50/30 border-l-2 border-l-red-500',
    };
  }
  if (level === 'MODERATE') {
    return {
      level: 'MODERATE',
      label: 'SAME-DAY // MODERATE',
      badgeClass: 'bg-amber-subtle text-amber-800 border border-amber-300',
      dotClass: 'bg-amber-500',
      stripClass: 'bg-amber-500',
      receiptBorderClass: 'border-amber-500/40',
      rowAccentClass: '',
    };
  }
  return {
    level: 'LOW',
    label: 'ROUTINE // LOW',
    badgeClass: 'bg-emerald-subtle text-emerald-booked border border-emerald-200',
    dotClass: 'bg-[#15803D]',
    stripClass: 'bg-[#15803D]',
    receiptBorderClass: 'border-[#15803D]/30',
    rowAccentClass: '',
  };
}

export function formatLanguageTag(detectedLanguage) {
  return String(detectedLanguage || 'English').trim().toUpperCase();
}
