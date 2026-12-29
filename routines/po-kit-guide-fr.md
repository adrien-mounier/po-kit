# Ce que le kit sait faire, et quand s'en servir

Vous n'avez jamais besoin du nom d'un skill : dites ce que vous voulez avec vos mots, et je choisis le skill. Le nom de chaque skill du kit commence par `po-kit`.

## 1. Commencer la journée

- **Quand** : chaque matin, avant votre première réunion, ou quand vous commencez.
- **Ce que vous obtenez** : ce qui est nouveau depuis la dernière fois, les quelques points qui méritent votre attention, un plan de la journée que vous validez, et votre page du jour.
- **Ce qu'il me faut** : vos réponses, une question à la fois.
- **Pour commencer** : « daily ». Pour la page seule, sans les questions : « morning ».
- **Skill** : `po-kit-daily`, `po-kit-morning`

## 2. Avancer sur le plan

- **Quand** : un bloc de travail de votre plan commence, ou vous avez une heure de libre.
- **Ce que vous obtenez** : le sujet en quelques lignes, ce que la session doit produire, et un premier jet ou la première question.
- **Ce qu'il me faut** : un oui à la session que je nomme, ou une autre.
- **Pour commencer** : « on commence »
- **Skill** : `po-kit-session`

## 3. Ajouter du nouveau

- **Quand** : vous sortez d'une réunion, on vous a promis quelque chose, une décision est prise, une date a bougé.
- **Ce que vous obtenez** : les faits clairs enregistrés tout de suite dans le bon sujet ; ceux qui sont douteux vous sont montrés d'abord.
- **Ce qu'il me faut** : vos notes telles quelles, même brouillonnes. Dites « n'enregistre pas » pour ce qui ne doit pas rester.
- **Pour commencer** : dites-le-moi, ou collez vos notes. Pour les notes déposées dans le dossier `inbox` : « collect ».
- **Skill** : `po-kit-capture`, `po-kit-collect`

## 4. Voir l'avancement

- **Quand** : avant une réunion, quand on vous demande des nouvelles, ou quand vous revenez à un sujet après un moment.
- **Ce que vous obtenez** : ce qui est décidé, promis, en retard ou encore ouvert, chaque point avec sa source.
- **Ce qu'il me faut** : le nom du sujet, ou rien pour tous les sujets.
- **Pour commencer** : « où en est-on sur le portail fournisseurs ? »
- **Skill** : `po-kit-context`

## 5. Ajouter un sujet

- **Quand** : on vous demande quelque chose de nouveau, ou un de vos sujets change, devient prioritaire ou se termine.
- **Ce que vous obtenez** : le sujet enregistré avec ce qu'il doit apporter, et sa place parmi les autres.
- **Ce qu'il me faut** : quelques réponses. « Je ne sais pas encore » en est une.
- **Pour commencer** : « nouveau sujet »
- **Skill** : `po-kit-subject`

## 6. Weekly pour le chef

- **Quand** : avant votre réunion de la semaine, ou quand votre chef veut un point.
- **Ce que vous obtenez** : une synthèse écrite, une présentation à montrer, et des notes privées pour vous seul.
- **Ce qu'il me faut** : un mot sur la charge de votre équipe, et les autres points à aborder.
- **Pour commencer** : « weekly »
- **Skill** : `po-kit-weekly`

## 7. Slides du comité

- **Quand** : un comité de pilotage a lieu dans quelques jours.
- **Ce que vous obtenez** : six slides à présenter ou à imprimer en PDF : l'avancement, les bénéfices, les décisions, les risques et ce qui est en retard.
- **Ce qu'il me faut** : la date du comité, quand je ne la vois pas dans votre agenda.
- **Pour commencer** : « dossier du comité »
- **Skill** : `po-kit-steering`

## 8. Tickets

- **Quand** : un ticket est peu clair ou trop gros, une réunion en demande de nouveaux, ou vous préparez l'ordre de votre backlog.
- **Ce que vous obtenez** : le texte exact que je propose, avant et après.
- **Ce qu'il me faut** : votre accord sur chaque texte. Je ne change aucun ticket sans lui.
- **Pour commencer** : « reformule le ticket 142 »
- **Skill** : `po-kit-backlog`

## 9. Enrichir le wiki

- **Quand** : vous apprenez comment une chose marche, qui décide de quoi, ou ce qu'un mot veut dire dans votre organisation.
- **Ce que vous obtenez** : une page du wiki écrite ou complétée, avec sa source, et une ligne qui le dit. Vous n'écrivez jamais de page vous-même.
- **Ce qu'il me faut** : votre explication, ou un texte que vous avez reçu.
- **Pour commencer** : expliquez-le-moi, ou collez le texte. Pour ce que vous avez écrit avant d'avoir le kit : « reprends mes anciennes notes ».
- **Skill** : `po-kit-capture`, `po-kit-wiki`

## 10. Interroger le wiki

- **Quand** : vous avez oublié comment une chose se passe, qui en décide ou pourquoi elle a été décidée.
- **Ce que vous obtenez** : la réponse, tirée de ce que vous m'avez expliqué ou donné, avec sa page et sa date, ou un simple « je ne sais pas ».
- **Ce qu'il me faut** : votre question.
- **Pour commencer** : « comment se passe une mise en production ? »
- **Skill** : `po-kit-context`

## 11. Corriger le wiki

- **Quand** : quelque chose dans le wiki est faux ou ancien, ne doit pas rester, ou vous voulez être sûr que tout est encore vrai.
- **Ce que vous obtenez** : la page corrigée, ou exactement ce qui partirait, avant que cela parte. Une vérification répare les liens et vous apporte trois doutes au plus.
- **Ce qu'il me faut** : ce qui est juste, ou votre oui avant que quoi que ce soit soit retiré.
- **Pour commencer** : dites-moi ce qui est faux, ou dites « oublie ça » ou « vérifie le wiki ».
- **Skill** : `po-kit-capture`, `po-kit-wiki`

## 12. Entretenir le kit

- **Quand** : vous voulez la nouvelle version, une copie de votre travail, revenir à un jour précédent, connecter un outil, ou quelque chose ne marche pas.
- **Ce que vous obtenez** : la seule chose demandée, après votre oui quand elle change votre travail.
- **Ce qu'il me faut** : un des mots ci-dessous.
- **Pour commencer** : « mise à jour », « sauvegarde », « restaurer », « connecte mon agenda », « signaler un problème », ou « quel dossier ouvrir »
- **Skill** : `po-kit`

## Les skills

| Skill | Ce qu'il fait | Ce que vous dites |
|---|---|---|
| `po-kit` | Entretient le kit, et montre cette aide | « aide » |
| `po-kit-daily` | Tient votre daily et planifie votre journée | « daily » |
| `po-kit-morning` | Écrit votre page du jour, sans les questions | « morning » |
| `po-kit-session` | Commence un bloc de travail de votre plan | « on commence » |
| `po-kit-capture` | Enregistre ce que vous me dites | dites-le-moi |
| `po-kit-collect` | Lit vos notes et les outils que vous avez connectés | « collect » |
| `po-kit-context` | Dit où en sont les choses et comment elles marchent | « où en est-on sur… » |
| `po-kit-wiki` | S'occupe de ce que je retiens | « vérifie le wiki », « oublie ça » |
| `po-kit-subject` | Enregistre une nouvelle demande, ou change un sujet | « nouveau sujet » |
| `po-kit-weekly` | Prépare votre weekly | « weekly » |
| `po-kit-steering` | Prépare les slides d'un comité de pilotage | « dossier du comité » |
| `po-kit-backlog` | Propose des changements aux tickets | « reformule le ticket… » |
