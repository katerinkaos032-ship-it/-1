	$(function(){
		//source 选择
		cur_year = new Date().getFullYear();
		var lang = $("#language").val();
		if(lang && lang.length > 0){
			$('#advance_search_form').attr("action" , $AppContext + lang + "/search");
			$('#fast_search_form').attr("action" , $AppContext + lang + "/search");
		} else {
			$('#advance_search_form').attr("action" , $AppContext + "search");
			$('#fast_search_form').attr("action" , $AppContext + "search");
		}

		$("div.cs_advanced input[type=text]").keyup(function(event){
			if(event.keyCode ==13){
				$('form[name="adv_search"] input[type=submit]').trigger("click");
			}
		});
		var sources = $(':radio[name=select_nodesearchname]');
		var sourceRadio = $(':checkbox.source');
		var formatDate = function (date){
			var year = date.getFullYear();
			var month = date.getMonth() + 1;
			var day = date.getDate()
			return year + "-" + 
			(month<10?"0" + month:month) + "-" +
			(day<10?"0" + day:day);
		};
		sources.click(function(){
			if($(this).val() == 'All' && $(this).attr('checked')) {
				sourceRadio.attr('checked',true);
			}else {
				sourceRadio.attr('checked',false);
			}
		});

		sourceRadio.click(function(){
			var flag = true;
			sourceRadio.each(function(){
				if(!$(this).attr('checked')) {
					flag = false;
					return false;
				}
			});
			sources.attr('checked',false);
			if(flag) {
				sources.eq(0).attr('checked',true);
			}else {
				sources.eq(1).attr('checked',true);
			}
		});

		$(':reset').click(function(){
			$(':text').not('[name=time_start]').val('');
			$(':radio[name=time_range]').attr('checked',false).eq(0).attr('checked',true);
			$(':radio[name=sortBy]').attr('checked',false).eq(0).attr('checked',true);
			
			
			sources.attr('checked',false).eq(0).attr('checked',true);
			sourceRadio.attr('checked',true);
		});
		
		$('form[name="adv_search"]').submit(function(){
			var cond = {};
			if(sourceRadio.filter(':checked').size() == 0) {
				alert('Please select a source or sources.');
				return false;
			}
			var timeMode = $(':input[name=time_range]').filter(':checked').val();
			if("all" == timeMode){
				cond.publishedDateFrom = null;
				cond.publishedDateTo = null;
			} else if ("today" == timeMode){
				var today = new  Date(); 
				var fromDay = new Date(today.getTime() + 0*24*60*60*1000);
				var pastOneDay = new Date(today.getTime() - 0*24*60*60*1000);
				cond.publishedDateFrom = formatDate(pastOneDay);
				cond.publishedDateTo = formatDate(fromDay);
			} else if ("week" == timeMode){
				var today = new  Date(); 
				var fromDay = new Date(today.getTime() + 0*24*60*60*1000);
				var pastWeek = new Date(today.getTime() - 7*24*60*60*1000);
				cond.publishedDateFrom = formatDate(pastWeek);
				cond.publishedDateTo = formatDate(fromDay);
			} else if ("month" == timeMode){
				var today = new  Date(); 
				var fromDay = new Date(today.getTime() + 0*24*60*60*1000);
				var pastMonth = new Date(today.getTime() - 30*24*60*60*1000);
				cond.publishedDateFrom = formatDate(pastMonth);
				cond.publishedDateTo = formatDate(fromDay);
			} else {
				var time_start = $(':text[name=time_start]').val();
				var time_end = $(':text[name=time_end]').val();
				if(time_start && !time_start.match(/[0-9]{4}\-[0-9]{2}\-[0-9]{2}/g)) {
					alert('Start date is not correct, re-enter please.');
					return false;
				}
				if(time_end && !time_end.match(/[0-9]{4}-[0-9]{2}-[0-9]{2}/g)) {
					alert('End date is not correct, re-enter please.');
					return false;
				}
				if(time_start.localeCompare(time_end) == 1) {
					alert('Date range is not correct. The start date should be before or the same as end date, re-enter please.');
					return false;
				}
				cond.publishedDateFrom = time_start;
				cond.publishedDateTo = time_end;
			}
//			$('#articleHidden').remove();
//			if($(':checkbox.article').filter(':checked').size() > 0) {
//				$('<input type="hidden" id="articleHidden" name="nodesearchname[]" />').val('article').appendTo('form#advance_search_form');
//			}
			var channel = [];
			var type = [];
			var sourceType = $(':input[name=select_nodesearchname]').filter(':checked').val();
			if('All'!= sourceType){
				$(':checkbox.article').filter(':checked').each(function (idx , item){
					channel.push($(item).val());
				});
				
				if(channel && channel.length > 0){
					type.push('story');
				}
				
				$(':checkbox.type').filter(':checked').each(function (idx , item){
					type.push($(item).val());
				});
			}
			if(($('input[name=title_all_text]').val() == '' && $('input[name=title_any_text]').val() == '' && $('input[name=title_not_text]').val() != '') || ($('input[name=content_all_text]').val() == '' && $('input[name=content_any_text]').val() == '' && $('input[name=content_not_text]').val() != '')) {
				alert('You must specified "All these words" or "At least one of these words" before filling "None of these words"!');
				return false;
			}
			var authorName = $.trim($(':input[name=author]').val());
//			if (authorName.length > 0 && authorName.indexOf(' ') != -1 && authorName.indexOf('"') == -1) {
//				$(':input[name=author]').val('"' + authorName + '"');
//				
//			}
			
			var sort = $(':input[name=sortBy]').filter(':checked').val();
			var duplication = $(':input[name=duplication]').filter(':checked').val();
			cond.author = authorName;
			cond.titleMust = $("#tm").val();
			cond.titleAny = $("#ta").val();
			cond.titleNot = $("#tn").val();
			cond.fullMust = $("#fm").val();
			cond.fullAny = $("#fa").val();
			cond.fullNot = $("#fn").val();
			cond.channel = channel;
			cond.type = type;
			if(type && type.length>=1){
				cond.curType = type[0];
			}
			cond.sort = sort;
			cond.duplication = duplication;
			var newCond = {};
			for (var key in cond){
				if(!cond[key] || cond[key] == null || cond[key] == ""){
					continue;
				}
				newCond[key] = cond[key];
			}
			$(":input[name=cond]").val(JSON.stringify(newCond))
		});
	});
