# Third-party components

Everything below is public open source. Licences are recorded as declared by their projects. Verify the exact version in the lockfiles before production.

| Component | Use | Licence | Source |
|---|---|---|---|
| React | Web UI | MIT | https://github.com/facebook/react |
| Vite | Web build | MIT | https://github.com/vitejs/vite |
| TypeScript | Web language | Apache-2.0 | https://github.com/microsoft/TypeScript |
| React Router | Web routing | MIT | https://github.com/remix-run/react-router |
| Lucide React | Icons | ISC | https://github.com/lucide-icons/lucide |
| qrcode.react | VPN QR codes | MIT | https://github.com/zpao/qrcode.react |
| Tailwind CSS | Utility CSS (compiled) | MIT | https://github.com/tailwindlabs/tailwindcss |
| Vitest | Web tests | MIT | https://github.com/vitest-dev/vitest |
| FastAPI | Backend API | MIT | https://github.com/fastapi/fastapi |
| Uvicorn | ASGI server | BSD-3-Clause | https://github.com/encode/uvicorn |
| SQLAlchemy | ORM | MIT | https://github.com/sqlalchemy/sqlalchemy |
| Alembic | Migrations | MIT | https://github.com/sqlalchemy/alembic |
| Pydantic | Validation | MIT | https://github.com/pydantic/pydantic |
| PyJWT | Session tokens | MIT | https://github.com/jpadilla/pyjwt |
| bcrypt | Password hashing | Apache-2.0 | https://github.com/pyca/bcrypt |
| cryptography | WireGuard keys | Apache-2.0 / BSD-3-Clause | https://github.com/pyca/cryptography |
| httpx | Provider HTTP calls | BSD-3-Clause | https://github.com/encode/httpx |
| pyotp | Staff TOTP enrollment/verification | BSD-3-Clause | https://github.com/pyauth/pyotp |
| pytest | Backend tests | MIT | https://github.com/pytest-dev/pytest |
| OkHttp | Android HTTPS client | Apache-2.0 | https://github.com/square/okhttp |
| AndroidX Security Crypto | Encrypted token/config storage | Apache-2.0 | https://developer.android.com/jetpack/androidx/releases/security |
| AndroidX Lifecycle | Coroutine scope for activities | Apache-2.0 | https://developer.android.com/jetpack/androidx/releases/lifecycle |
| WireGuard / AmneziaWG | VPN references (not vendored) | GPL-2.0 / NOASSERTION | https://github.com/WireGuard/wireguard-linux , https://github.com/amnezia-vpn/amneziawg-linux-kernel-module |
| Xray-core | Optional adapter reference (not vendored) | MPL-2.0 | https://github.com/XTLS/Xray-core |
| Flirexa, RosPanel, Veil, FreeLink | Architecture references only; no source copied | MIT / AGPL-3.0 / MIT / MIT | See PHASE-1-AUDIT.md |

No code was copied from RosPanel (AGPL-3.0) or from the live LoweVPN site besides the two brand SVG assets documented in `docs/BRAND-ASSETS.md`.
