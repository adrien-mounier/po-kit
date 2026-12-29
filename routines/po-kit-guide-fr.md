# Ce que le kit sait faire, et quand s'en servir

Dites ce que vous voulez avec vos mots, et je choisis le skill. Vous pouvez aussi l'appeler par son nom. Le nom de chaque skill du kit commence par `po-kit`.

## 1. Commencer la journée

- **Quand** : chaque matin, avant votre première réunion, ou quand vous commencez. C'est aussi le seul moment où je lis ce qui est arrivé : vos mails, vos chats, vos tickets et vos notes.
- **Ce que vous obtenez** : ce qui est nouveau depuis la dernière fois, les quelques points qui méritent votre attention, un plan de la journée que vous validez, et votre page du jour.
- **Ce qu'il me faut** : vos réponses, une question à la fois.
- **Pour commencer** : « daily »
- **Skill** : `po-kit-start-daily`

## 2. Voir la page du jour

- **Quand** : vous voulez votre journée d'un coup d'œil, à toute heure.
- **Ce que vous obtenez** : une page : votre plan, les réunions et ce qu'il faut savoir pour chacune, ce qu'il faut faire d'abord et qui attend votre réponse. Elle dit quand les nouveautés ont été lues : seul le daily les lit.
- **Ce qu'il me faut** : rien.
- **Pour commencer** : « page du jour »
- **Skill** : `po-kit-create-day-page`

## 3. Commencer un travail prévu

- **Quand** : un bloc de travail de votre plan commence, ou vous voulez avancer sur ce que vous avez prévu aujourd'hui.
- **Ce que vous obtenez** : le projet en quelques lignes, ce que le bloc doit produire, et un premier jet ou la première question. À la fin, votre plan est coché.
- **Ce qu'il me faut** : le nom du travail. Sans lui, je propose le bloc de cette heure.
- **Pour commencer** : « on commence », ou nommez-le : « on travaille sur ce que j'ai prévu à 10 h »
- **Skill** : `po-kit-start-planned-work`

## 4. Ajouter un projet

- **Quand** : on vous demande quelque chose de nouveau, ou vous prenez un projet que je ne connais pas.
- **Ce que vous obtenez** : le projet enregistré, avec ce qu'il faut suivre pour lui et les bénéfices qu'il doit apporter.
- **Ce qu'il me faut** : quelques réponses. « Je ne sais pas encore » en est une.
- **Pour commencer** : « nouveau projet »
- **Skill** : `po-kit-add-project`

## 5. Mettre à jour un projet

- **Quand** : vous sortez d'une réunion, on vous a promis quelque chose, une décision est prise, une date a bougé, un bénéfice est mesuré, ou un projet se termine.
- **Ce que vous obtenez** : les faits clairs enregistrés tout de suite dans le bon projet ; ceux qui sont douteux vous sont montrés d'abord. Ce qui mérite de rester dans le wiki y va aussi : vous ne triez jamais.
- **Ce qu'il me faut** : vos notes telles quelles, même brouillonnes. Dites « n'enregistre pas » pour ce qui ne doit pas rester.
- **Pour commencer** : dites-le-moi, ou collez vos notes.
- **Skill** : `po-kit-update-project`

## 6. Poser une question sur un projet

- **Quand** : avant une réunion, quand on vous demande des nouvelles, ou quand vous revenez à un projet après un moment.
- **Ce que vous obtenez** : où il en est, ce qui est décidé et pourquoi, qui a promis quoi, les risques, l'historique ou un détail technique, chaque point avec sa source. Je dis ce que je ne sais pas.
- **Ce qu'il me faut** : votre question et le nom du projet, ou rien pour tous les projets.
- **Pour commencer** : « où en est-on sur le portail fournisseurs ? », ou « parle-moi de » et son nom
- **Skill** : `po-kit-ask-about-project`

## 7. Classer vos projets

- **Quand** : vous avez plus de projets que de temps, ou on vous demande lequel passe en premier.
- **Ce que vous obtenez** : vos projets dans l'ordre, selon ce qu'ils apportent et leur facilité, avec leur risque à côté, et la raison de chaque note.
- **Ce qu'il me faut** : un oui aux notes que je propose, ou les vôtres.
- **Pour commencer** : « classe mes projets »
- **Skill** : `po-kit-rank-projects`

## 8. Préparer le weekly

- **Quand** : avant votre réunion de la semaine, ou quand votre chef veut un point.
- **Ce que vous obtenez** : une synthèse écrite, une présentation à montrer, et des notes privées pour vous seul. Quand les nouveautés n'ont pas été lues aujourd'hui, je propose d'abord un daily.
- **Ce qu'il me faut** : un mot sur la charge de votre équipe, et les autres points à aborder.
- **Pour commencer** : « weekly »
- **Skill** : `po-kit-prepare-weekly`

## 9. Préparer un comité de pilotage

- **Quand** : un comité de pilotage a lieu dans quelques jours.
- **Ce que vous obtenez** : des slides à présenter ou à imprimer en PDF, sur les seuls projets de ce comité : l'avancement, les bénéfices, les décisions, les risques et les prochaines étapes.
- **Ce qu'il me faut** : les projets concernés. Je les retiens pour le prochain.
- **Pour commencer** : « comité de pilotage »
- **Skill** : `po-kit-prepare-steering-committee`

## 10. Écrire des tickets

- **Quand** : un ticket est peu clair ou trop gros, ou une réunion en demande de nouveaux.
- **Ce que vous obtenez** : le texte exact que je propose, avant et après.
- **Ce qu'il me faut** : votre accord sur chaque texte. Je ne change aucun ticket sans lui.
- **Pour commencer** : « reformule le ticket 142 », « crée un ticket » ou « découpe le ticket 142 »
- **Skill** : `po-kit-write-tickets`

## 11. Vérifier le backlog

- **Quand** : avant un affinage, ou quand le backlog a grossi et que vous ne vous y fiez plus.
- **Ce que vous obtenez** : les tickets qui ne sont pas prêts, en double, oubliés ou contraires à une décision, ou un ordre pour le haut de la liste. Je ne change rien.
- **Ce qu'il me faut** : rien, sauf un outil de tickets que je peux lire.
- **Pour commencer** : « vérifie le backlog » ou « ordonne le backlog »
- **Skill** : `po-kit-review-backlog`

## 12. Enrichir le wiki

- **Quand** : vous apprenez comment une chose marche, qui décide de quoi, ou ce qu'un mot veut dire dans votre organisation, ou ce que j'en dis est faux.
- **Ce que vous obtenez** : une page du wiki écrite, complétée ou corrigée, avec sa source, et une ligne qui le dit. Vous n'écrivez jamais de page vous-même.
- **Ce qu'il me faut** : votre explication, ou un texte que vous avez reçu.
- **Pour commencer** : expliquez-le-moi, ou collez le texte. Pour ce que vous avez écrit avant d'avoir le kit : « reprends mes anciennes notes ».
- **Skill** : `po-kit-add-to-wiki`

## 13. Interroger le wiki

- **Quand** : vous avez oublié comment une chose se passe, qui en décide ou ce qu'un mot veut dire.
- **Ce que vous obtenez** : la réponse, tirée de ce que vous m'avez expliqué ou donné, avec sa page et sa date, ou un simple « je ne sais pas ».
- **Ce qu'il me faut** : votre question.
- **Pour commencer** : « comment se passe la mise en prod ? »
- **Skill** : `po-kit-ask-wiki`

## 14. Vérifier le wiki

- **Quand** : une fois par semaine, quand le daily le dit, ou quand vous doutez que tout soit encore vrai.
- **Ce que vous obtenez** : les liens et les pages réparés, et trois doutes au plus à trancher.
- **Ce qu'il me faut** : votre réponse sur ces doutes.
- **Pour commencer** : « vérifie le wiki »
- **Skill** : `po-kit-check-wiki`

## 15. Oublier une information

- **Quand** : vous m'avez dit quelque chose qui ne doit pas rester.
- **Ce que vous obtenez** : exactement ce qui partirait, avant que cela parte, puis les endroits qui le gardent encore, comme les anciennes sauvegardes.
- **Ce qu'il me faut** : votre oui avant que quoi que ce soit soit retiré.
- **Pour commencer** : « oublie ça »
- **Skill** : `po-kit-forget-information`

## 16. Obtenir de l'aide

- **Quand** : vous ne savez pas quoi dire, quel dossier ouvrir, ou quelque chose ne marche pas.
- **Ce que vous obtenez** : la liste des skills, la réponse, ou un rapport du problème sans les noms, que vous lisez puis transmettez.
- **Ce qu'il me faut** : un des mots ci-dessous.
- **Pour commencer** : « aide », « quel dossier ouvrir », « signaler un problème », ou « montre-moi sur un exemple »
- **Skill** : `po-kit-help`

## 17. Changer les réglages

- **Quand** : vous voulez connecter un outil, changer vos horaires ou l'endroit de vos sauvegardes, ou garder vos remarques sur les personnes.
- **Ce que vous obtenez** : le seul réglage changé, et ce que cela change pour vous.
- **Ce qu'il me faut** : le réglage et sa nouvelle valeur.
- **Pour commencer** : « connecte mon agenda », « mes horaires sont 9 h à 18 h », ou « change un réglage »
- **Skill** : `po-kit-change-settings`

## 18. Mettre à jour et sauvegarder

- **Quand** : une nouvelle version est sortie, vous voulez une copie de votre travail, ou revenir à un jour précédent.
- **Ce que vous obtenez** : la seule chose demandée, après votre oui quand elle change votre travail.
- **Ce qu'il me faut** : un des mots ci-dessous.
- **Pour commencer** : « mise à jour », « sauvegarde » ou « restaurer »
- **Skill** : `po-kit-update-and-backup`
