// A release gate that is closed. The published base components open every gate; one of them (the combobox's use of
// ElementInternals) cannot run under the synthetic shadow, so the synthetic build closes it, as a page that runs the
// synthetic shadow must.
export default { isOpen: () => false };
