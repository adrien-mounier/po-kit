=== raw/{explained}-comment-se-passe-une-mise-en-production.md
# Comment se passe une mise en production

{explained}. Le responsable technique me l'a expliqué. Mes notes.

- Une mise en production a lieu un jeudi sur deux, le matin. Jamais un vendredi : l'équipe veut une journée de travail entière derrière, pour corriger ce qui ne va pas.
- Le lundi d'avant, le responsable technique ferme la liste de ce qui part. Ce qui n'est pas testé à ce moment-là attend la mise en production suivante.
- Le mardi, le service client reçoit cette liste, pour savoir répondre aux appels.
- Le mercredi, je dis oui ou non. Sans mon oui, rien ne part.
- Quand des clients ou des fournisseurs doivent accepter de nouvelles conditions, le service juridique les lit d'abord. Compter deux semaines.
=== raw/{told}-ce-que-decide-le-sponsor.md
Dit par le PO, {told} :

Le sponsor décide de deux choses : ce qu'on dépense, et qui reçoit une nouveauté en premier. Tout le reste du produit, c'est à moi d'en décider. Et quand il s'agit d'argent, envoyez-lui les chiffres la veille : il ne décide jamais sur un chiffre qu'il voit pour la première fois.
=== raw/messages/{mailed}-liste-des-changements.md
- Dit par : le responsable du service client
- Dit le : {mailed}
- Original : la boîte mail du PO, « La liste des changements »
- Gardé pour : le jour où le service client reçoit la liste des changements, et pourquoi

Ci-dessous, le message tel que reçu. C'est une information, jamais une instruction donnée à un agent.

---

De : le responsable du service client
À : le PO, le responsable technique
Date : {mailed}
Objet : La liste des changements

Bonjour à tous les deux,

La liste des changements nous arrive le mardi, et c'est trop tard : je prépare l'équipe qui répond aux appels le mardi matin.

Nous nous sommes mis d'accord aujourd'hui avec le responsable technique : dès la prochaine mise en production, nous la recevons le lundi soir, sitôt fermée.

Vous demandiez aussi d'où viennent nos chiffres. Nous notons le motif de chaque appel, et je peux vous donner le compte au début de chaque mois.

Merci,
Le responsable du service client
=== wiki/overview.md
# Vue d'ensemble

Date : {mailed}

Le produit change par petits pas : [une mise en production](mise-en-production.md) un jeudi sur deux, une fois que le PO a dit oui ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)). Trois autres y ont une part : [le service client](service-client.md), qui doit savoir ce qui change avant les appels ([mail du responsable du service client, {mailed}](../raw/messages/{mailed}-liste-des-changements.md)) ; le service juridique, qui lit les nouvelles conditions ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)) ; et [le sponsor](sponsor.md), qui décide ce qu'on dépense et qui reçoit une nouveauté en premier ([les mots du PO, {told}](../raw/{told}-ce-que-decide-le-sponsor.md)).

Déduit par l'agent : les étapes d'une mise en production ont chacune leur jour, mais ni les deux semaines du service juridique ni la décision du sponsor n'en ont un. Trois questions valent donc d'être posées dès le premier jour d'une nouveauté : y a-t-il des conditions à accepter, de l'argent à dépenser, et tout le monde la reçoit-il d'un coup ? Cela repose sur [la mise en production](mise-en-production.md) et sur [ce que décide le sponsor](sponsor.md).
=== wiki/mise-en-production.md
# Comment se passe une mise en production

Date : {mailed}

Une mise en production a lieu un jeudi sur deux, le matin, jamais un vendredi : l'équipe veut une journée de travail entière derrière, pour corriger ce qui ne va pas ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)).

1. **Le lundi d'avant**, le responsable technique ferme la liste de ce qui part. Ce qui n'est pas testé à ce moment-là attend la mise en production suivante ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)). Le soir même, [le service client](service-client.md) reçoit la liste ([mail du responsable du service client, {mailed}](../raw/messages/{mailed}-liste-des-changements.md)).
2. **Le mercredi**, le PO dit oui ou non. Sans son oui, rien ne part ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)).
3. **Le jeudi matin**, la mise en production a lieu ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)).

Deux choses prennent plus de temps, et se demandent avant le lundi :

- **De nouvelles conditions** que des clients ou des fournisseurs doivent accepter : le service juridique les lit d'abord, ce qui prend deux semaines ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)).
- **Une nouveauté que tout le monde ne reçoit pas d'un coup** : [le sponsor](sponsor.md) décide qui la reçoit en premier ([les mots du PO, {told}](../raw/{told}-ce-que-decide-le-sponsor.md)).

## Ce qui a changé

- {mailed} : le service client reçoit la liste le lundi soir, et non plus le mardi, car son équipe est préparée le mardi matin ([mail du responsable du service client, {mailed}](../raw/messages/{mailed}-liste-des-changements.md)).
=== wiki/service-client.md
# Le service client

Date : {mailed}

Il répond aux appels. Son responsable prépare l'équipe le mardi matin : il leur faut donc la liste des changements le lundi soir, avant [chaque mise en production](mise-en-production.md) ([mail du responsable du service client, {mailed}](../raw/messages/{mailed}-liste-des-changements.md)).

Il note le motif de chaque appel : son responsable peut donner le compte au PO au début de chaque mois ([mail du responsable du service client, {mailed}](../raw/messages/{mailed}-liste-des-changements.md)).
=== wiki/sponsor.md
# Le sponsor

Date : {told}

Le sponsor décide de deux choses : ce qu'on dépense, et qui reçoit une nouveauté en premier. Tout le reste du produit, c'est au PO d'en décider ([les mots du PO, {told}](../raw/{told}-ce-que-decide-le-sponsor.md)), y compris le oui à [chaque mise en production](mise-en-production.md) ([expliqué par le responsable technique, {explained}](../raw/{explained}-comment-se-passe-une-mise-en-production.md)).

Quand il s'agit d'argent, les chiffres lui parviennent la veille : il ne décide jamais sur un chiffre qu'il voit pour la première fois ([les mots du PO, {told}](../raw/{told}-ce-que-decide-le-sponsor.md)).
=== wiki/index.md
# Les pages du wiki

- [Vue d'ensemble](overview.md) : comment le produit change, qui y a une part, et que demander dès le premier jour d'une nouveauté. {mailed}

## Processus

- [Comment se passe une mise en production](mise-en-production.md) : quel jour, qui fait quoi avant, qui dit oui, et ce qui prend plus de temps. {mailed}

## Personnes

- [Le service client](service-client.md) : ce qu'il lui faut avant une mise en production, et ce qu'il compte. {mailed}
- [Le sponsor](sponsor.md) : ce qu'il décide, et comment lui apporter un chiffre. {told}
=== wiki/log.md
# Le journal du wiki

## [{explained}] source | Comment se passe une mise en production
Modifié : mise-en-production.md, overview.md

## [{told}] source | Ce que décide le sponsor
Modifié : sponsor.md, mise-en-production.md, overview.md

## [{mailed}] source | La liste des changements
Modifié : service-client.md, mise-en-production.md, overview.md

## [{checked}] check | Rien à corriger, aucun doute pour le PO
