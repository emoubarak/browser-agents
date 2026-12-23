"""Test d'acceptation de #20 : formes conjuguées des mots du clic final (écrit par Claude, protégé)."""
import pytest
from browser_agents.final_words import is_final

@pytest.mark.parametrize("w", ["Poster", "Publiez", "Programmez", "Envoyez", "Partagez", "Post", "Publier", "Programmer"])
def test_final(w):
    assert is_final(w), w

@pytest.mark.parametrize("w", ["Add post", "Annuler", "Brouillon", "Suivant", "Public", "Publications", "Publicité", "Posts", "Postes", "Programmes", "Programme", "Sender", "Shared with me", "Planification"])
def test_pas_final(w):
    assert not is_final(w), w
