import { useEffect, useRef } from 'react';
import { Box, Typography } from '@mui/material';
import VideocamOffIcon from '@mui/icons-material/VideocamOff';
import VideocamIcon from '@mui/icons-material/Videocam';

/**
 * LiveFeed — displays the live webcam feed with synchronized bounding-box overlay.
 */
export default function LiveFeed({
  frame,
  faces = [],
  frameSize = { width: 640, height: 480 },
  framesScanned = 0,
  isActive,
  localVideoRef,
  cameraError,
}) {
  const overlayRef = useRef(null);

  useEffect(() => {
    const canvas = overlayRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (!isActive || frame || !Array.isArray(faces) || faces.length === 0) return;

    for (const face of faces) {
      const [x1, y1, x2, y2] = face.bbox || [0, 0, 0, 0];
      const w = x2 - x1;
      const h = y2 - y1;
      if (w <= 0 || h <= 0) continue;

      const isKnown = !!face.is_known;
      const color = isKnown ? '#10b981' : '#ef4444';
      ctx.strokeStyle = color;
      ctx.lineWidth = 3;
      ctx.strokeRect(x1, y1, w, h);

      const label = isKnown
        ? `${face.name} (${((face.confidence || 0) * 100).toFixed(1)}%)`
        : 'UNKNOWN';

      ctx.font = 'bold 14px Inter, sans-serif';
      const textWidth = ctx.measureText(label).width;
      const labelY = Math.max(22, y1);

      ctx.fillStyle = color;
      ctx.fillRect(x1, labelY - 22, textWidth + 12, 22);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(label, x1 + 6, labelY - 6);
    }
  }, [faces, isActive, frame, frameSize]);

  return (
    <Box
      sx={{
        position: 'relative',
        width: '100%',
        aspectRatio: `${frameSize.width}/${frameSize.height}`,
        borderRadius: 3,
        overflow: 'hidden',
        background: '#0f172a',
        border: isActive
          ? '2px solid rgba(2, 132, 199, 0.6)'
          : '2px solid rgba(148, 163, 184, 0.2)',
        boxShadow: isActive ? '0 0 24px rgba(2, 132, 199, 0.15)' : 'none',
        transition: 'all 0.3s ease',
      }}
    >
      {/* Keep video mounted (opacity toggle instead of display:none so Chromium decodes frames immediately) */}
      <video
        ref={localVideoRef}
        muted
        playsInline
        autoPlay
        style={{
          position: 'absolute',
          inset: 0,
          width: '100%',
          height: '100%',
          objectFit: 'contain',
          opacity: isActive ? 1 : 0,
          pointerEvents: 'none',
        }}
      />

      {/* Synchronized client-side bounding box overlay */}
      {isActive && !frame && (
        <canvas
          ref={overlayRef}
          width={frameSize.width}
          height={frameSize.height}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'contain',
            pointerEvents: 'none',
          }}
        />
      )}

      {/* Annotated frame from WebSocket mode */}
      {frame && isActive && (
        <img
          src={`data:image/jpeg;base64,${frame}`}
          alt="Annotated Camera Feed"
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'contain',
            display: 'block',
          }}
        />
      )}

      {/* Inactive placeholder */}
      {!isActive && !cameraError && (
        <Box
          sx={{
            position: 'relative',
            zIndex: 1,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            width: '100%',
            height: '100%',
            gap: 1,
            color: '#94a3b8',
          }}
        >
          <VideocamIcon sx={{ fontSize: 48, opacity: 0.4 }} />
          <Typography variant="body2" sx={{ opacity: 0.7, fontWeight: 500 }}>
            Camera inactive — start a session to begin
          </Typography>
        </Box>
      )}

      {/* Camera error */}
      {cameraError && (
        <Box
          sx={{
            position: 'relative',
            zIndex: 2,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            width: '100%',
            height: '100%',
            gap: 1.5,
            color: '#ef4444',
            px: 3,
            textAlign: 'center',
          }}
        >
          <VideocamOffIcon sx={{ fontSize: 48 }} />
          <Typography variant="body2" sx={{ fontWeight: 600 }}>
            {cameraError}
          </Typography>
        </Box>
      )}

      {/* LIVE badge */}
      {isActive && (
        <Box
          sx={{
            position: 'absolute',
            top: 16,
            left: 16,
            zIndex: 3,
            display: 'flex',
            alignItems: 'center',
            gap: 1,
            bgcolor: 'rgba(0,0,0,0.65)',
            backdropFilter: 'blur(8px)',
            borderRadius: 2,
            px: 1.5,
            py: 0.5,
          }}
        >
          <Box
            sx={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              bgcolor: '#ef4444',
              animation: 'pulse 1.5s infinite',
              '@keyframes pulse': {
                '0%': { opacity: 1, transform: 'scale(1)' },
                '50%': { opacity: 0.5, transform: 'scale(1.3)' },
                '100%': { opacity: 1, transform: 'scale(1)' },
              },
            }}
          />
          <Box sx={{ color: '#fff', fontSize: '0.75rem', fontWeight: 700, letterSpacing: '0.05em' }}>
            LIVE
          </Box>
        </Box>
      )}

      {/* AI scanning status badge */}
      {isActive && (
        <Box
          sx={{
            position: 'absolute',
            top: 16,
            right: 16,
            zIndex: 3,
            display: 'flex',
            alignItems: 'center',
            gap: 0.75,
            bgcolor: 'rgba(0,0,0,0.65)',
            backdropFilter: 'blur(8px)',
            borderRadius: 2,
            px: 1.5,
            py: 0.5,
            color: faces.some((f) => f.is_known) ? '#34d399' : '#cbd5e1',
            fontSize: '0.7rem',
            fontWeight: 600,
          }}
        >
          <VideocamIcon sx={{ fontSize: 14 }} />
          {framesScanned > 0
            ? faces.length > 0
              ? `AI: ${faces.length} face(s) detected`
              : `AI Scanning (${framesScanned})`
            : 'Starting AI feed...'}
        </Box>
      )}
    </Box>
  );
}
