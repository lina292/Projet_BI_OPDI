"""Secure CLI utility to create the first AirAnalytics/OPDI administrator without hardcoded passwords."""

from __future__ import annotations

import getpass
import sys

from backend.services.auth_service import bootstrap_first_admin, get_bootstrap_status


def main() -> int:
    status = get_bootstrap_status()
    if not status["needs_bootstrap"]:
        print(
            f"Initialisation déjà effectuée ({status['total_users']} utilisateur(s), "
            f"{status['active_admins']} administrateur(s) actif(s))."
        )
        return 1

    print("=== Création sécurisée du premier administrateur ===")
    username = input("Nom d'utilisateur : ").strip()
    email = input("Email : ").strip()
    full_name = input("Nom complet : ").strip()
    password = getpass.getpass("Mot de passe (min. 8 caractères) : ")
    confirm = getpass.getpass("Confirmer le mot de passe : ")
    if password != confirm:
        print("Erreur : les mots de passe ne correspondent pas.")
        return 1

    res = bootstrap_first_admin(username, email, full_name, password)
    print(f"✅ Administrateur '{res['user']['username']}' créé avec succès.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
