import React, { useState } from 'react';
import { QrCode, X } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';

interface ShareQRCodeProps {
  url: string;
  label?: string;
  defaultOpen?: boolean;
  dark?: boolean;
}

/**
 * Generates a scannable QR code strictly client-side (zero external API calls).
 * Prevents leaking private live-location share tokens to third-party QR servers.
 */
export const ShareQRCode: React.FC<ShareQRCodeProps> = ({
  url,
  label = 'Scan on phone to open live tracking',
  defaultOpen = false,
  dark = false,
}) => {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className={`w-full sm:w-auto px-3.5 py-2 rounded-lg font-bold text-xs inline-flex items-center justify-center gap-1.5 border transition-colors cursor-pointer ${
          dark
            ? 'bg-slate-700 hover:bg-slate-600 border-slate-600 text-white'
            : 'bg-white hover:bg-slate-100 border-slate-300 text-slate-800'
        }`}
      >
        {open ? <X className="w-3.5 h-3.5" /> : <QrCode className="w-3.5 h-3.5" />}
        <span>{open ? 'Hide QR Code' : 'Scan QR Code'}</span>
      </button>

      {open && (
        <div
          className={`p-4 rounded-xl border flex flex-col items-center gap-2.5 text-center ${
            dark
              ? 'bg-slate-900/90 border-slate-700 text-slate-200'
              : 'bg-white border-slate-200 text-slate-700 shadow-sm'
          }`}
        >
          <div className="bg-white p-3 rounded-xl border border-slate-200 inline-block">
            <QRCodeSVG value={url} size={172} level="M" includeMargin={false} />
          </div>
          <p className="text-xs font-semibold">{label}</p>
          <p className={`text-[10px] ${dark ? 'text-slate-400' : 'text-slate-500'}`}>
            Generated locally in your browser — share token is never sent to any QR service.
          </p>
        </div>
      )}
    </div>
  );
};
