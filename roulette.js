(function () {
    'use strict';
    const firebaseConfig = {
        apiKey: "AIzaSyDR3H4M7oe6OQEb2fDHLToPBnB-E-1klcU",
        authDomain: "fairdrawsa7b.firebaseapp.com",
        projectId: "fairdrawsa7b",
        storageBucket: "fairdrawsa7b.firebasestorage.app",
        messagingSenderId: "825848915636",
        appId: "1:825848915636:web:2a7b8d8bdf0fc7fbf799e1",
        measurementId: "G-YFKKLPK6PS"
    };

    const script = document.createElement('script');
    script.type = 'module';
    script.textContent = `
        import { initializeApp } from "https://www.gstatic.com/firebasejs/10.8.0/firebase-app.js";
        import { getFirestore, collection, onSnapshot, query, where } from "https://www.gstatic.com/firebasejs/10.8.0/firebase-firestore.js";

        const app = initializeApp(${JSON.stringify(firebaseConfig)});
        const db = getFirestore(app);
        const tg = window.Telegram?.WebApp;
        if (tg) { tg.expand(); tg.ready(); }

        const root = document.body;
        root.style.cssText = "margin:0; padding:0; font-family:system-ui; background:linear-gradient(135deg,#1a1a2e,#16213e); color:#fff; display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:100vh; overflow:hidden;";
        
        const titleEl = document.createElement('h1');
        titleEl.textContent = "جاري التحميل...";
        titleEl.style.cssText = "color:#ffcc00; font-size:1.5rem; margin-bottom:20px;";
        root.appendChild(titleEl);

        const wheelContainer = document.createElement('div');
        wheelContainer.style.cssText = "position:relative; width:320px; height:320px;";
        const pointer = document.createElement('div');
        pointer.style.cssText = "position:absolute; top:-10px; left:50%; transform:translateX(-50%); border-left:16px solid transparent; border-right:16px solid transparent; border-top:30px solid #ffcc00; z-index:10;";
        const canvas = document.createElement('canvas');
        canvas.width = 320; canvas.height = 320;
        canvas.style.cssText = "border-radius:50%; box-shadow:0 0 30px rgba(255,200,0,0.4); transition:transform 0.05s linear;";
        wheelContainer.appendChild(pointer); wheelContainer.appendChild(canvas);
        root.appendChild(wheelContainer);

        const resultEl = document.createElement('div');
        resultEl.style.cssText = "margin-top:20px; font-size:1.3rem; color:#ffcc00; font-weight:bold;";
        root.appendChild(resultEl);

        const ctx = canvas.getContext('2d');
        const colors = ['#FF6B6B', '#4ECDC4', '#FFE66D', '#A78BFA', '#F472B6', '#34D399', '#FB923C', '#60A5FA'];
        let participants = [], isSpinning = false, rotation = 0;

        function drawWheel(names) {
            const n = Math.max(names.length, 8), arc = (Math.PI * 2) / n, cx = 160, cy = 160, r = 160;
            ctx.clearRect(0, 0, 320, 320);
            for (let i = 0; i < n; i++) {
                const start = i * arc - Math.PI / 2, end = start + arc;
                ctx.beginPath(); ctx.moveTo(cx, cy); ctx.arc(cx, cy, r, start, end); ctx.closePath();
                ctx.fillStyle = colors[i % colors.length]; ctx.fill(); ctx.strokeStyle = '#1a1a2e'; ctx.lineWidth = 2; ctx.stroke();
                if (names[i]) {
                    ctx.save(); ctx.translate(cx, cy); ctx.rotate(start + arc / 2); ctx.textAlign = 'right';
                    ctx.fillStyle = '#1a1a2e'; ctx.font = 'bold 12px sans-serif';
                    ctx.fillText(names[i].slice(0, 10), r - 15, 5); ctx.restore();
                }
            }
            ctx.beginPath(); ctx.arc(cx, cy, 30, 0, Math.PI * 2); ctx.fillStyle = '#1a1a2e'; ctx.fill(); ctx.strokeStyle = '#ffcc00'; ctx.lineWidth = 3; ctx.stroke();
        }

        function spin(winnerName) {
            if (isSpinning || participants.length === 0) return;
            isSpinning = true;
            const n = Math.max(participants.length, 8), arcDeg = 360 / n;
            const winnerIdx = participants.findIndex(p => p.name === winnerName);
            const targetIdx = winnerIdx !== -1 ? winnerIdx : Math.floor(Math.random() * participants.length);
            const targetRot = rotation + 360 * 5 + (360 - targetIdx * arcDeg - arcDeg / 2);
            const startRot = rotation, startTime = performance.now(), duration = 4000;
            function frame(now) {
                const t = Math.min((now - startTime) / duration, 1), eased = 1 - Math.pow(1 - t, 3);
                rotation = startRot + (targetRot - startRot) * eased;
                canvas.style.transform = \`rotate(\${rotation}deg)\`;
                if (t < 1) requestAnimationFrame(frame);
                else { isSpinning = false; resultEl.textContent = \`🏆 الفائز: \${winnerName}\`; if (tg) tg.HapticFeedback.notificationOccurred('success'); }
            }
            requestAnimationFrame(frame);
        }

        const giveawaysRef = collection(db, "giveaways");
        onSnapshot(query(giveawaysRef, where("status", "==", "active")), (snap) => {
            if (snap.empty) { titleEl.textContent = "لا يوجد سحب شغال"; return; }
            const gDoc = snap.docs[0], g = gDoc.data();
            titleEl.textContent = g.title + " - " + g.prize;
            onSnapshot(collection(db, "giveaways", gDoc.id, "participants"), (pSnap) => {
                participants = pSnap.docs.map(d => ({ name: d.data().first_name || d.data().username || "مجهول" }));
                drawWheel(participants.map(p => p.name));
            });
        });

        onSnapshot(query(giveawaysRef, where("status", "==", "ended")), (snap) => {
            if (snap.empty) return;
            const latest = snap.docs[0].data();
            if (latest.seed && participants.length > 0 && !isSpinning) {
                const randomWinner = participants[Math.floor(Math.random() * participants.length)].name;
                spin(randomWinner);
            }
        });
    `;
    document.head.appendChild(script);
})();
