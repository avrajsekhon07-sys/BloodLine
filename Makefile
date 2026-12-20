SHELL           := /usr/bin/zsh

### ---------------------------------------------------
### Icons
### ---------------------------------------------------
ICONS_FOLDER	:= assets/icons
ICONS		+= simple/github simple/googlecolab simple/googleslides

### ---------------------------------------------------
### Make Documentation
### ---------------------------------------------------
ENV 		:= emacs
CONDA_ROOT	:= ~/miniconda3

# HOST left blank to enable the default defined in the
# underlying toolkit
HOST		:=

# The default behaviour for PORT in this Makefile is
# defined to use a random 4-digit port.  To use a
# specific port use PORT=NNNN while invocation.  To
# revert to default behaviour of the underlying
# toolkit, explicitly invoke with empty value,
# i.e. PORT="".
PORT		:=
localport	 = $(shell				\
  echo $$(( 1000 + ($$RANDOM % 9000) ))			\
)

# Use `ADDR="HOST:PORT"' as a shorthand instead of
# `HOST="HOST" PORT="PORT"'
ADDR		:= $(and $(or $(HOST),$(PORT)),		\
  $(or $(HOST),localhost):$(or $(PORT),$(localport))	\
)
ADDR_SWITCH	:= $(and $(ADDR),-a $(ADDR))

PYTHONPATH	:= $${PYTHONPATH}:$${PWD}:$${PWD}/src

mkdocs		+= source $(CONDA_ROOT)/bin/activate
mkdocs		+= $(ENV) ; PYTHONPATH=$(PYTHONPATH)
mkdocs		+= mkdocs

docserve : icons
	$(mkdocs) serve $(ADDR_SWITCH) --livereload

docbuild : icons
	$(mkdocs) build

docs : docserve

icons : $(ICONS_FOLDER) ${ICONS:%=$(ICONS_FOLDER)/%.svg}
$(ICONS_FOLDER)/simple/%.svg: $(ICONS_FOLDER)/simple
	wget "https://simpleicons.org/icons/$(*).svg" 	\
	  -O $(@)

$(ICONS_FOLDER)/simple $(ICONS_FOLDER) :
	mkdir -p $(@)
### ---------------------------------------------------

### ---------------------------------------------------
### Model evaluation (synthetic data)
### ---------------------------------------------------
# Seeds a throwaway SQLite database with synthetic data, compares the forecasting models
# (baseline, exponential smoothing, SARIMA, XGBoost), checks shortage flags and donor matching,
# and writes docs/evaluation-results.{md,json}.  Usage: make evaluate [PYTHON=path/to/python]
PYTHON		?= python3
evaluate : SHELL := /bin/sh
evaluate :
	cd code/backend && $(PYTHON) scripts/run_evaluation.py

.PHONY : evaluate
