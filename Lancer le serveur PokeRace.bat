@echo off
rem PokeRace : le serveur de la course en un double-clic. Il tourne tant que cette fenetre reste
rem ouverte : la fermer (ou Ctrl+C) l'arrete.
rem Le mot de passe de la course n'est jamais ecrit dans ce fichier : il est demande la premiere
rem fois, puis garde par Windows (la variable POKERACE_PASSWORD de ton compte).
title Serveur PokeRace
cd /d "%~dp0"

if defined POKERACE_PASSWORD goto password_ok
echo Premier lancement : tape le mot de passe de la course (celui du pokerace.cfg de tes amis).
set /p "POKERACE_PASSWORD=Mot de passe : "
if not defined POKERACE_PASSWORD goto password_ok
setx POKERACE_PASSWORD "%POKERACE_PASSWORD%" >nul
echo Mot de passe garde pour les prochaines fois.
:password_ok

set "PY=python"
where python >nul 2>nul || set "PY=py -3"

echo.
echo Serveur PokeRace : page d'organisation sur http://localhost:8080/admin
echo.
%PY% pokerace\server.py --host tailscale --roms "%~dp0build-pc-dist\windows\pokemon-ds-wide\roms"
echo.
echo Le serveur s'est arrete (le message juste au-dessus dit pourquoi).
pause
