# BusinessLogic

Microserviciu responsabil pentru implementarea logicii interne a aplicației.

Pagina `/business/history` afișează ultimele 50 de căutări și redări ale utilizatorului autentificat.

Pagina `/business/recommendations` afișează recomandările din biblioteca proprie și cele externe (Deezer),
obținute separat de la microserviciile `internal-recommendation` și `external-recommendation`. Melodiile externe pot fi adăugate în bibliotecă cu butonul
„Add to library” (ruta `POST /business/import_external`).
