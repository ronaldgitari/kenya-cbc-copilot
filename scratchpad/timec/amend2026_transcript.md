# The Teachers Service Commission Code of Regulations for Teachers (Amendment) Regulations, 2026

Citation: Legal Notice No. 218/2026 (Legislative Supplement No. 134), Kenya Gazette
Supplement No. 244, 21st October, 2026. Made under s.47(2) of the Teachers Service
Commission Act (Cap. 212). Source document:
9d3c692e-L.N_218_TSC_Code_of_Regulations_for_Teachers_Amendment_Regulations_2026.pdf
(11 pages, gazette pp.2405-2415). Transcribed page-image-by-page-image, same
discipline as the base CORT and Code of Conduct transcripts (even though this
PDF's text layer was confirmed clean on spot-check, every page was still read
directly from its image).

STRUCTURAL NOTE -- WHY THIS FILE DOESN'T LOOK LIKE cort_transcript.md: this
instrument is an *amending* Legal Notice, not a self-contained code. It has no
"PART"-divided body of its own; instead it has 7 numbered clauses that each
instruct a change to "the principal Regulations" (the base CORT), and clause 3
happens to contain, in full, the complete substituted text of the principal
Regulations' Regulation 20. To reuse governance_transcript_parser.py's existing
"## PART ... / **N. Title.**" parser unchanged (rather than writing a second,
amendment-specific parser), this file wraps all 7 clauses in ONE synthetic
`## PART I` heading that is NOT printed anywhere in the actual gazette --
flagged here so nobody mistakes it for real structure.

NUMBERING SCHEME FOR THIS FILE (a deliberate, documented choice, not a parsing
accident): most clauses are numbered by their own clause sequence in the
gazette (1, 2, 4, 5, 6, 7). The one exception is clause 3, which is filed as
**regulation 20** -- not clause "3" -- because its content IS the complete,
self-contained replacement text of the base instrument's Regulation 20 (a true
1:1 substitution), and giving it citation_code CORT26-R20 is what lets the
loader wire `regulatory_provisions.superseded_by_provision_id` on the base
CORT-R20 row to this one. Clauses 2, 4 and 5, by contrast, are NOT full
replacement text of the regulations they touch -- they are short amending
instructions ("insert this definition", "delete this sub-paragraph"). Their
citation codes (CORT26-R2, CORT26-R4, CORT26-R5) should NOT be treated as "the
current full text of" Reg 3/23/25 -- they are deltas, and anyone building a
retrieval/grounding layer against this instrument needs to keep that
distinction (a real limitation of the current schema, which models full
supersession via superseded_by_provision_id/amends_provision_id but has no
"partial amendment of" relationship -- flagging as a gap, not working around it
silently).

SCHEDULES NOTE: clauses 6 and 7 substitute the base instrument's First and
Second Schedules wholesale. They are kept here as ordinary numbered clauses
(regulation_number 6 and 7), NOT run through the "## SCHEDULES" /
`regulatory_schedules` path, because that table also has no "supersedes" hook
for schedules yet (same gap as above, one level down). Treat CORT26-R6 /
CORT26-R7's full_text as the new Form A / Certificate of Registration content
for now; wiring an actual schedule-level supersession is future schema work.

No "## SCHEDULES" section follows in this file for that reason -- everything
belongs under the one synthetic Part below.

## PART I — AMENDING PROVISIONS (synthetic heading, not printed in the source)

**1. Citation.** These Regulations may be cited as the Teachers Service
Commission Code of Regulations for Teachers (Amendment) Regulations, 2026.

**2. Amendment of regulation 3 of the principal Regulations.** [Printed margin
note: "Sub. Leg."] Regulation 3 of the Teachers Service Commission Code of
Regulations for Teachers, in these Regulations referred to as "the principal
Regulations", is amended by inserting the following new definition in proper
alphabetical sequence — "teaching subject" means a learning area that a person
has competency, skill and qualification and intends to teach, or has
previously taught.

**20. Eligibility for registration.** The principal Regulations are amended by
deleting regulation 20 and substituting therefor the following new regulation —

20. (1) A person shall be eligible for registration in the category of an
early childhood development education teacher under the sub-category of a
diploma teacher, if the person —

(a) holds either a Diploma in Early Childhood Development Education or Diploma
in Early Childhood Development Education in the Montessori Curriculum;

(b) has attained a mean grade of at least C in the Kenya Certificate of
Secondary Education Examination or its equivalent; and

(c) in the case of a person with a disability, has attained a mean grade of at
least C- in the Kenya Certificate of Secondary Education Examination or its
equivalent.

(2) A person shall be eligible for registration in the category of an early
childhood development education teacher under the sub-category of a graduate
teacher, if the person —

(a) holds a Bachelors' degree in Early Childhood Development Education; and

(b) has attained a mean grade of at least C+ in the Kenya Certificate of
Secondary Education Examination or its equivalent.

(3) A person shall be eligible for registration in the category of a primary
education teacher in the sub-category of a certificate teacher if the person —

(a) holds a certificate in primary teacher education; and

(b) has attained a mean grade of at least C in the Kenya Certificate of
Secondary Education examination or its equivalent.

(4) A person shall be eligible for registration in the category of a primary
education teacher in the sub-category of a diploma teacher if the person —

(a) holds either a Diploma in Education or Diploma in Special Needs Education
(Primary Option);

(b) has attained a mean grade of C in the Kenya Certificate of Secondary
Education Examination or its equivalent; and

(c) in the case of a person with a disability, has attained a mean grade of at
least C- in the Kenya Certificate of Secondary Education Examination or its
equivalent.

(5) A person shall be eligible for registration in the category of a primary
education teacher in the sub-category of a graduate teacher if the person —

(a) holds a Bachelors' Degree of Education (Special Needs Education) (Primary
Option); and

(b) has attained a mean grade of at least C+ in the Kenya Certificate of
Secondary Education Examination or its equivalent.

(6) A person shall be eligible for registration in the category of a post
primary education teacher in the sub-category of a diploma teacher if the
person —

(a) holds a Diploma in Education, whose transcript indicates the cluster of
units that correspond to two teaching subjects:

Provided that the requirement of the cluster of units corresponding to two
teaching subjects shall not apply where the cluster of units correspond to any
of the following teaching subjects — (i) pre-technical studies; (ii) creative
arts; (iii) science and technology; (iv) integrated science; (v) theatre and
film; (vi) music; (vii) music and dance; (viii) sports and recreation; (ix)
physical education; (x) fine arts; (xi) home science; (xii) mathematics; (xiii)
computer studies; (xiv) agriculture; (xv) aviation; (xvi) building
construction; (xvii) electricity; (xviii) metalwork; (xix) power mechanics;
(xx) woodwork; (xxi) media technology; (xxii) marine and fisheries technology;
or (xxiii) guidance and counselling;

(b) has attained a mean grade of C in the Kenya Certificate of Secondary
Education Examination or its equivalent;

(c) has attained a grade of at least C+ in two teaching subjects:

Provided that this requirement shall not apply where the grade is attained in
any of the following teaching subjects — (i) creative arts; (ii) science and
technology; (iii) integrated science; (iv) theatre and film; (v) music; (vi)
music and dance; (vii) sports and recreation; (viii) physical education; (ix)
fine arts; (x) home science; (xi) mathematics; (xii) computer studies; (xiii)
agriculture; (xiv) aviation; (xv) building construction; (xvi) electricity;
(xvii) metalwork; (xviii) power mechanics; (xix) woodwork; (xx) media
technology; (xxi) marine and fisheries technology; or (xxii) guidance and
counselling; and

(d) in the case of a person with a disability, the grade referred to in
sub-paragraph (c) shall be C.

(7) A person shall be eligible for registration in the category of a post
primary education teacher in the sub-category of a graduate teacher if the
person —

(a) holds a Bachelors' Degree of Education, Bachelors' Degree of Arts or
Bachelors' Degree of Science, whose transcript indicates the cluster of units
that correspond to two teaching subjects:

provided that in the case of Bachelors' Degree of Arts and Bachelors' Degree of
Science — (i) the person holds a post graduate diploma in education except for
a person who holds a Bachelors' Degree of Science in Agricultural Education and
Extension; and (ii) the requirement of the cluster of units corresponding to
two teaching subjects shall not apply where the cluster of units correspond to
any of the following teaching subjects — (A) pre-technical studies; (B)
creative arts; (C) science and technology; (D) integrated science; (E) theatre
and film; (F) music; (G) music and dance; (H) sports and recreation; (I)
physical education; (J) fine arts; (K) home science; (L) mathematics; (M)
computer studies; (N) agriculture; (O) aviation; (P) building construction; (Q)
electricity; (R) metalwork; (S) power mechanics; (T) woodwork; (U) media
technology; (V) marine and fisheries technology; or (W) guidance and
counselling;

(b) has attained a mean grade of C+ in the Kenya Certificate of Secondary
Education Examination or its equivalent:

Provided that where a person did not attain the mean grade, the person holds a
diploma in secondary teacher education; and

(c) has attained a grade of at least C+ in two teaching subjects:

Provided that this requirement shall not apply where the grade is attained in
any of the following teaching subjects — (i) creative arts; (ii) science and
technology; (iii) integrated science; (iv) theatre and film; (v) music; (vi)
music and dance; (vii) sports and recreation; (viii) physical education; (ix)
fine arts; (x) home science; (xi) mathematics; (xii) computer studies; (xiii)
agriculture; (xiv) aviation; (xv) building construction; (xvi) electricity;
(xvii) metalwork; (xviii) power mechanics; (xix) woodwork; (xx) media
technology; (xxi) marine and fisheries technology; or (xxii) guidance and
counselling.

(8) A person shall be eligible for registration in the category of a post
primary education teacher in the sub-category of special needs education if
the person —

(a) holds a Bachelors' Degree of Education (Special Needs Education);

(b) has attained a mean grade of at least C+ in the Kenya Certificate of
Secondary Education Examination or its equivalent;

(c) has attained a grade of at least C+ in a teaching subject in the Kenya
Certificate of Secondary Education Examination or its equivalent; and

(d) has specialized in at least one area of disability in a curriculum
approved by the Kenya Institute of Curriculum Development.

(9) A person shall be eligible for registration in the category of an adult
basic education teacher if the person —

(a) holds a Diploma in Adult and Continuing Education; and

(b) has attained a mean grade of at least C in the Kenya Certificate of
Secondary Education Examination or its equivalent.

**4. Amendment of regulation 23 of the principal Regulations.** Regulation 23
of the principal Regulations is amended —

(a) in paragraph (1) —

(i) in the opening statement, by deleting the words "in the manner set out in
Form A under the First Schedule" and substituting therefor the words "made in
the form set out in the First Schedule";

(ii) by inserting the following new sub-paragraph immediately after paragraph
(i) — (ia) the category and sub-category of registration;

(iii) by deleting sub-paragraph (m);

(b) in paragraph (2), by deleting sub-paragraph (f);

(c) by deleting paragraph (4).

**5. Amendment of regulation 25 of the principal Regulations.** Regulation 25
of the principal Regulations is amended by inserting the words "in the category
and sub-category of registration" immediately after the word "registration".

**6. Substitution of the First Schedule of the principal Regulations.** The
principal Regulations are amended by deleting the First Schedule and
substituting therefor the following new Schedule —

FIRST SCHEDULE (r.23(1)) — "APPLICATION FOR REGISTRATION". Part A — Details of
Applicant: ID No./Passport, Surname, First Name, Other Names, Religion, Date of
Birth, Gender (M/F), Permanent Address, P.O. Box, Postal Code, Town/City,
County, Sub-County, Email, Current Address, P.O. Box, Postal Code, Town/City,
Telephone, Nationality. Part B — Category of Registration (tick one
sub-category): 1. Early Childhood Education Teacher (1.1 Diploma Teacher, 1.2
Graduate Teacher); 2. Primary Teacher (2.1 Certificate Teacher, 2.2 Diploma
Teacher, 2.3 Graduate Teacher); 3. Post Primary Teacher (3.1 Diploma Teacher,
3.2 Graduate Teacher, 3.3 Special needs education); 4. Adult Basic Education
Teacher. Part C — Academic Qualifications (table, one row each for Primary /
Secondary / College or University level): Level of education, Name of
institution, From, To, Specialisation, Qualification, Serial number of
qualifications, Year of qualification. Part D — Other Particulars: 1. Teaching
Subjects (up to 5, (a)-(e)); 2. Have you ever been dismissed from service?
(Civil Service, Public Service, Teaching Service or Private) Yes/No, if yes
specify details; 3. Have you ever been convicted of any offence in a court?
Yes/No, if yes specify details; 4. Are you a person with disability? Yes/No, if
yes specify type of disability. Part E — Declaration: declarant confirms the
information given is true to the best of their knowledge; Name, Signature,
Date.

**7. Substitution of the Second Schedule of the principal Regulations.** The
principal Regulations are amended by deleting the Second Schedule and
substituting therefor the following new Schedule —

SECOND SCHEDULE (r.25) — "CERTIFICATE OF REGISTRATION". "IT IS HEREBY CERTIFIED
that: [name] of postal address number [...] and identity card number [...] or
passport number [...] having met the requirements for entry into the teaching
service has been registered as a teacher in the [...] Category and [...]
sub-category and have had their name entered in the Register of Teachers
established in accordance with Section 24 of the Teachers Service Commission
Act and has been issued with Teacher Registration Number [...]." Signature,
Name, Dated — Secretary, Teachers Service Commission.

Signed: JAMLECK MUTURI, Chairperson of the Teachers Service Commission (this
instrument carries only the Chairperson's signature block, not a Secretary's —
unlike the Code of Conduct instrument, which carried both).

Printed and published by the Government Printer, Nairobi.

**[TRANSCRIPT COMPLETE — all 11 pages read and transcribed; all 7 amending
clauses present (numbered 1, 2, 20, 4, 5, 6, 7 per the numbering-scheme note
above); no gaps in what the source actually contains.]**
