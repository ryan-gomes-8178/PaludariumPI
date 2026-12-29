// Client-only exports exclude addresses, credentials, transport packets and backup history.
export function exportLighting(filename, data) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify({ format: 'PaludariumPI lighting v1', ...data }, null, 2)], { type: 'application/json' }),
  );
  const link = document.createElement('a');
  link.href = url;
  link.download = filename + '.json';
  try {
    link.click();
  } finally {
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
